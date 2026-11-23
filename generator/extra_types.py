"""CyberGoatz additions to the generator: more variable types.

Kept in its own module so the upstream modules stay close to upstream. The caller
(`var_generator.generate_randomized_arg`) seeds `random` per variable before it
calls `generate_extra`, so every value depends only on the seed and the
variable's position in the variables file, exactly like the upstream types.

Types (options are keys of the variable in the variables file):

int        min, max (inclusive whole numbers); prohibited
hex        length (default 8); case: lower (default) or upper; prohibited
choice     values: [list of strings or numbers]; prohibited
pattern    pattern: text with {class:count} placeholders; prohibited
           classes: d digits, l lowercase, u uppercase, a letters and digits,
           A uppercase and digits, w lowercase and digits, x hex lowercase,
           X hex uppercase.   Examples: "AKIA{A:16}", "02:00:5e:{x:2}:{x:2}:{x:2}"
timestamp  min, max (UTC, ISO 8601 such as "2026-11-04T23:00:00Z", or a date);
           step (seconds, default 1); format (strftime, default
           "%Y-%m-%dT%H:%M:%SZ"); prohibited
mac        prefix (leading octets, default "02"); separator (default ":");
           case: lower (default) or upper; prohibited

Depending on an earlier variable (`relative_to: <name>`, int and timestamp only):
`min` and `max` are then offsets from that variable's value (whole numbers for
int, seconds for timestamp).

Extra exclusions, for every type including the upstream ones:

prohibited_ranges    list of [low, high] pairs (int, port, ip, timestamp)
prohibited_patterns  list of regular expressions; a value fully matching one is redrawn
different_from       name, or list of names, of earlier variables whose value must differ

A value is always a non-empty string without `$`, backslash, double quote or
control characters: the training service substitutes answers with a Java
`replaceAll`, where `$` and backslash are special.
"""

from __future__ import annotations

import ipaddress
import random
import re
import string
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from generator.var_object import Variable

EXTRA_TYPES = ('int', 'hex', 'choice', 'pattern', 'timestamp', 'mac')
MAX_TRIES = 10000
MAX_LENGTH = 512
FORBIDDEN_CHARS = '$\\"'
DEFAULT_TIMESTAMP_FORMAT = '%Y-%m-%dT%H:%M:%SZ'

PATTERN_CLASSES = {
    'd': string.digits,
    'l': string.ascii_lowercase,
    'u': string.ascii_uppercase,
    'a': string.ascii_letters + string.digits,
    'A': string.ascii_uppercase + string.digits,
    'w': string.ascii_lowercase + string.digits,
    'x': string.digits + 'abcdef',
    'X': string.digits + 'ABCDEF',
}
PLACEHOLDER = re.compile(r'\{([^{}:]*):([^{}]*)\}')


class VariableError(ValueError):
    """A variable in the variables file is declared wrongly."""


def _fail(var: Variable, message: str) -> VariableError:
    return VariableError(f"APG variable '{var.name}' (type {var.type}): {message}")


def _option(var: Variable, key: str) -> Any:
    return (getattr(var, 'options', None) or {}).get(key)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _prohibited(var: Variable) -> set[str]:
    return {str(item) for item in (var.prohibited or [])}


def _check_value(var: Variable, value: str) -> str:
    if not value:
        raise _fail(var, 'the generated value is empty')
    if len(value) > MAX_LENGTH:
        raise _fail(var, f'the generated value is longer than {MAX_LENGTH} characters')
    if any(char in FORBIDDEN_CHARS or ord(char) < 32 or ord(char) == 127 for char in value):
        raise _fail(var, 'a value may not contain $, backslash, double quote or control characters')
    return value


def _retry(var: Variable, draw: Callable[[], str]) -> str:
    """Draw until the value is not prohibited."""
    prohibited = _prohibited(var)
    for _ in range(MAX_TRIES):
        value = draw()
        if value not in prohibited:
            return _check_value(var, value)
    raise _fail(var, 'every value drawn was prohibited; widen the range or shorten `prohibited`')


def _reference(var: Variable, done: dict[str, Variable]) -> Variable | None:
    """The earlier variable named by `relative_to`, if any."""
    name = _option(var, 'relative_to')
    if name is None:
        return None
    if not isinstance(name, str) or name not in done:
        raise _fail(var, f"`relative_to` must name a variable declared earlier in the file, got '{name}'")
    if done[name].type.lower() != var.type.lower():
        raise _fail(var, f"`relative_to` must point at another {var.type} variable; '{name}' is {done[name].type}")
    return done[name]


def _int(var: Variable, done: dict[str, Variable]) -> str:
    low, high = var.min, var.max
    if not isinstance(low, int) or not isinstance(high, int) or isinstance(low, bool) or isinstance(high, bool):
        raise _fail(var, '`min` and `max` must be whole numbers')
    if low > high:
        raise _fail(var, '`min` is greater than `max`')
    reference = _reference(var, done)
    base = int(reference.generated_value) if reference is not None else 0
    return _retry(var, lambda: str(base + random.randint(low, high)))  # nosec B311


def _hex(var: Variable, done: dict[str, Variable]) -> str:
    length = 8 if var.length is None else var.length
    if not _is_int(length) or not 1 <= length <= MAX_LENGTH:
        raise _fail(var, f'`length` must be a whole number from 1 to {MAX_LENGTH}')
    case = _option(var, 'case') or 'lower'
    if case not in ('lower', 'upper'):
        raise _fail(var, '`case` must be lower or upper')
    alphabet = PATTERN_CLASSES['x' if case == 'lower' else 'X']
    return _retry(var, lambda: ''.join(random.choice(alphabet) for _ in range(length)))  # nosec B311


def _choice(var: Variable, done: dict[str, Variable]) -> str:
    values = _option(var, 'values')
    if not isinstance(values, list) or not values:
        raise _fail(var, '`values` must be a non-empty list')
    if any(isinstance(item, (dict, list, bool)) or item is None for item in values):
        raise _fail(var, '`values` may only hold strings and numbers (quote true, false and null)')
    prohibited = _prohibited(var)
    allowed = [str(item) for item in values if str(item) not in prohibited]
    if not allowed:
        raise _fail(var, 'every entry of `values` is prohibited')
    for value in allowed:
        _check_value(var, value)
    return random.choice(allowed)  # nosec B311


def _pattern_parts(var: Variable) -> list[Any]:
    """Split the pattern into literal strings and (alphabet, count) placeholders."""
    pattern = _option(var, 'pattern')
    if not isinstance(pattern, str) or not pattern:
        raise _fail(var, '`pattern` must be a non-empty string')
    parts: list[Any] = []
    position = 0
    for match in PLACEHOLDER.finditer(pattern):
        parts.append(pattern[position : match.start()])
        name, count = match.group(1), match.group(2)
        if name not in PATTERN_CLASSES:
            raise _fail(var, f"unknown placeholder class '{name}'; use one of {', '.join(PATTERN_CLASSES)}")
        if not count.isascii() or not count.isdigit() or not 1 <= int(count) <= MAX_LENGTH:
            raise _fail(var, f"placeholder count '{count}' must be a whole number from 1 to {MAX_LENGTH}")
        parts.append((PATTERN_CLASSES[name], int(count)))
        position = match.end()
    parts.append(pattern[position:])
    if any(isinstance(part, str) and ('{' in part or '}' in part) for part in parts):
        raise _fail(var, 'stray { or } in `pattern`; placeholders look like {d:4}')
    if not any(isinstance(part, tuple) for part in parts):
        raise _fail(var, '`pattern` has no placeholder, so every seed would give the same value')
    return parts


def _pattern(var: Variable, done: dict[str, Variable]) -> str:
    parts = _pattern_parts(var)

    def draw() -> str:
        return ''.join(
            part if isinstance(part, str) else ''.join(random.choice(part[0]) for _ in range(part[1]))  # nosec B311
            for part in parts
        )

    return _retry(var, draw)


def _to_datetime(var: Variable, key: str) -> datetime:
    value = getattr(var, key)
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime(value.year, value.month, value.day)
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        except ValueError as exc:
            raise _fail(var, f"`{key}` is not an ISO 8601 date or time: '{value}'") from exc
    else:
        raise _fail(var, f'`{key}` must be an ISO 8601 date or time')
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _timestamp(var: Variable, done: dict[str, Variable]) -> str:
    reference = _reference(var, done)
    if reference is not None:
        low, high = var.min, var.max
        if not isinstance(low, int) or not isinstance(high, int) or isinstance(low, bool) or isinstance(high, bool):
            raise _fail(var, 'with `relative_to`, `min` and `max` are whole numbers of seconds')
        base = reference.moment
        start, end = base + timedelta(seconds=low), base + timedelta(seconds=high)
    else:
        start, end = _to_datetime(var, 'min'), _to_datetime(var, 'max')
    if start > end:
        raise _fail(var, '`min` is later than `max`')
    step = _option(var, 'step')
    step = 1 if step is None else step
    if not _is_int(step) or step < 1:
        raise _fail(var, '`step` must be a whole number of seconds, 1 or more')
    out_format = _option(var, 'format') or DEFAULT_TIMESTAMP_FORMAT
    if not isinstance(out_format, str):
        raise _fail(var, '`format` must be a strftime string')
    slots = int((end - start).total_seconds()) // step

    def draw() -> str:
        moment = start + timedelta(seconds=step * random.randint(0, slots))  # nosec B311
        var.moment = moment  # used by `relative_to` and `prohibited_ranges`
        return str(moment.strftime(out_format))

    return _retry(var, draw)


def _mac(var: Variable, done: dict[str, Variable]) -> str:
    prefix = _option(var, 'prefix')
    prefix = '02' if prefix is None else prefix
    separator = _option(var, 'separator')
    separator = ':' if separator is None else separator
    case = _option(var, 'case') or 'lower'
    if case not in ('lower', 'upper'):
        raise _fail(var, '`case` must be lower or upper')
    if separator not in (':', '-', ''):
        raise _fail(var, '`separator` must be ":", "-" or empty')
    digits = re.sub(r'[:\-.]', '', str(prefix))
    if not re.fullmatch(r'(?:[0-9a-fA-F]{2}){0,5}', digits):
        raise _fail(var, '`prefix` must be 0 to 5 octets of hex digits, such as "02:00:5e"')
    octets = [digits[i : i + 2] for i in range(0, len(digits), 2)]
    alphabet = PATTERN_CLASSES['x']

    def draw() -> str:
        rest = [''.join(random.choice(alphabet) for _ in range(2)) for _ in range(6 - len(octets))]  # nosec B311
        value = separator.join(octets + rest)
        return value.lower() if case == 'lower' else value.upper()

    return _retry(var, draw)


_GENERATORS: dict[str, Callable[[Variable, dict[str, Variable]], str]] = {
    'int': _int,
    'hex': _hex,
    'choice': _choice,
    'pattern': _pattern,
    'timestamp': _timestamp,
    'mac': _mac,
}


def generate_extra(var: Variable, done: dict[str, Variable] | None = None) -> str:
    """Return the value of a variable whose type is one of EXTRA_TYPES.

    `done` maps the names of the variables generated so far to their objects.
    """
    return _GENERATORS[var.type.lower()](var, done or {})


# Extra exclusions, usable with every type.

RANGE_TYPES = ('int', 'port', 'ip', 'ipv4', 'timestamp')


def _as_list(var: Variable, key: str) -> list[Any]:
    value = _option(var, key)
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _range_bound(var: Variable, bound: Any) -> Any:
    """A `prohibited_ranges` bound converted for comparison with the variable's value."""
    kind = var.type.lower()
    try:
        if kind in ('int', 'port'):
            if not _is_int(bound):
                raise ValueError(bound)
            return bound
        if kind in ('ip', 'ipv4'):
            return int(ipaddress.IPv4Address(str(bound)))
        holder = Variable(var.name, var.type, bound, bound, [], None)
        return _to_datetime(holder, 'min')
    except ValueError as exc:
        raise _fail(var, f"`prohibited_ranges` bound '{bound}' does not fit the type") from exc


def _comparable(var: Variable) -> Any:
    kind = var.type.lower()
    if kind in ('int', 'port'):
        return int(var.generated_value)
    if kind in ('ip', 'ipv4'):
        return int(ipaddress.IPv4Address(var.generated_value))
    return var.moment


def constraints(var: Variable, done: dict[str, Variable]) -> Callable[[], bool] | None:
    """Check the extra exclusions of a variable and return a test for its value.

    Returns None when the variable declares none, so the upstream types keep
    drawing exactly once and give the same values as before.
    """
    ranges = _as_list(var, 'prohibited_ranges')
    patterns = _as_list(var, 'prohibited_patterns')
    others = _as_list(var, 'different_from')
    if not ranges and not patterns and not others:
        return None

    bounds = []
    if ranges and var.type.lower() not in RANGE_TYPES:
        raise _fail(var, f'`prohibited_ranges` works with {", ".join(RANGE_TYPES)} only')
    for pair in ranges:
        if not isinstance(pair, list) or len(pair) != 2:
            raise _fail(var, '`prohibited_ranges` is a list of [low, high] pairs')
        low, high = _range_bound(var, pair[0]), _range_bound(var, pair[1])
        if low > high:
            raise _fail(var, f'`prohibited_ranges` pair {pair} has low above high')
        bounds.append((low, high))

    compiled = []
    for pattern in patterns:
        try:
            compiled.append(re.compile(str(pattern)))
        except re.error as exc:
            raise _fail(var, f"`prohibited_patterns` entry '{pattern}' is not a valid regular expression") from exc

    for name in others:
        if not isinstance(name, str) or name not in done:
            raise _fail(var, f"`different_from` must name variables declared earlier in the file, got '{name}'")

    def accepted() -> bool:
        value = var.generated_value
        if any(pattern.fullmatch(value) for pattern in compiled):
            return False
        if any(done[name].generated_value == value for name in others):
            return False
        if bounds:
            comparable = _comparable(var)
            if any(low <= comparable <= high for low, high in bounds):
                return False
        return True

    return accepted
