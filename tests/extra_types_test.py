"""Tests for the added variable types: int, hex, choice, pattern, timestamp."""

from __future__ import annotations

import io
import json
import os
import re
from datetime import datetime
from typing import Any
from unittest import TestCase

from generator.extra_types import VariableError
from generator.var_generator import generate
from generator.var_parser import parser_var_file

SEEDS = range(300)


def values_for(yaml_text: str, seed: int) -> dict[str, str]:
    """Generate the way the sandbox runner does: parse a variables file, then generate."""
    variables = parser_var_file(io.StringIO(yaml_text))
    assert variables is not None
    return generate(variables, seed)


def one(yaml_text: str, seed: int = 31) -> str:
    return values_for(yaml_text, seed)['v']


class LegacyTypes(TestCase):
    """The upstream types must keep giving the values they gave before the new types."""

    def test_values_unchanged(self) -> None:
        with open(os.path.join('tests', 'legacy_values.json'), encoding='utf-8') as file:
            golden = json.load(file)
        with open(os.path.join('tests', 'legacy_variables.yml'), encoding='utf-8') as file:
            text = file.read()
        self.assertEqual(len(golden), 224)
        for seed, expected in golden.items():
            self.assertEqual(values_for(text, int(seed)), expected, f'seed {seed}')

    def test_new_type_after_old_ones_does_not_move_them(self) -> None:
        old = 'a:\n  type: password\n  length: 12\nb:\n  type: ip\n  min: 10.0.0.2\n  max: 10.0.0.200\n'
        new = old + 'c:\n  type: int\n  min: 1\n  max: 9\n'
        for seed in SEEDS:
            before, after = values_for(old, seed), values_for(new, seed)
            self.assertEqual((before['a'], before['b']), (after['a'], after['b']))

    def test_unknown_type_fails(self) -> None:
        with self.assertRaisesRegex(VariableError, "'v': unknown type 'integer'"):
            one('v:\n  type: integer\n')


class ValueChecker(TestCase):
    def check(self, yaml_text: str, accept: Any, min_distinct: int = 2) -> set[str]:
        seen = set()
        for seed in SEEDS:
            value = one(yaml_text, seed)
            self.assertIsInstance(value, str)
            self.assertTrue(accept(value), f'seed {seed}: {value!r}')
            self.assertEqual(value, one(yaml_text, seed), 'same seed, same value')
            seen.add(value)
        self.assertGreaterEqual(len(seen), min_distinct)
        return seen


class NewTypes(ValueChecker):
    def test_int(self) -> None:
        text = 'v:\n  type: int\n  min: 100\n  max: 104\n  prohibited: [102, "103"]\n'
        seen = self.check(text, lambda v: v in ('100', '101', '104'), 3)
        self.assertEqual(seen, {'100', '101', '104'})
        self.check('v:\n  type: int\n  min: -5\n  max: 5\n', lambda v: -5 <= int(v) <= 5, 8)
        self.assertEqual(one('v:\n  type: int\n  min: 7\n  max: 7\n'), '7')

    def test_hex(self) -> None:
        self.check('v:\n  type: hex\n', lambda v: re.fullmatch(r'[0-9a-f]{8}', v), 250)
        self.check('v:\n  type: hex\n  length: 32\n  case: upper\n', lambda v: re.fullmatch(r'[0-9A-F]{32}', v), 300)
        self.check('v:\n  type: hex\n  length: 1\n  prohibited: ["0", a]\n', lambda v: re.fullmatch(r'[1-9b-f]', v), 10)

    def test_choice(self) -> None:
        text = (
            'v:\n  type: choice\n  values: [files.example.net, cdn-sync.example.org, 8443, svc-backup]\n'
            '  prohibited: [svc-backup]\n'
        )
        seen = self.check(text, lambda v: v in ('files.example.net', 'cdn-sync.example.org', '8443'), 3)
        self.assertEqual(len(seen), 3)

    def test_pattern(self) -> None:
        self.check('v:\n  type: pattern\n  pattern: "AKIA{A:16}"\n', lambda v: re.fullmatch(r'AKIA[A-Z0-9]{16}', v), 300)
        mac = 'v:\n  type: pattern\n  pattern: "02:00:5e:{x:2}:{x:2}:{x:2}"\n'
        self.check(mac, lambda v: re.fullmatch(r'02:00:5e(:[0-9a-f]{2}){3}', v), 290)
        self.check('v:\n  type: pattern\n  pattern: "TRK-{u:4}-{d:2}"\n', lambda v: re.fullmatch(r'TRK-[A-Z]{4}-\d\d', v), 290)
        mixed = 'v:\n  type: pattern\n  pattern: "{l:3}{w:2}{a:2}{X:2}{d:1}"\n'
        self.check(mixed, lambda v: re.fullmatch(r'[a-z]{3}[a-z0-9]{2}[A-Za-z0-9]{2}[0-9A-F]{2}\d', v), 300)
        ids = 'v:\n  type: pattern\n  pattern: "id-{d:1}"\n  prohibited: [id-0, id-1]\n'
        self.check(ids, lambda v: re.fullmatch(r'id-[2-9]', v), 8)

    def test_timestamp(self) -> None:
        def between(low: str, high: str) -> Any:
            def accept(value: str) -> bool:
                return low <= value <= high and datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ') is not None

            return accept

        self.check(
            'v:\n  type: timestamp\n  min: "2026-11-04T23:00:00Z"\n  max: "2026-11-04T23:59:59Z"\n',
            between('2026-11-04T23:00:00Z', '2026-11-04T23:59:59Z'),
            200,
        )
        # Unquoted YAML timestamps and dates arrive as datetime / date objects.
        self.check(
            'v:\n  type: timestamp\n  min: 2026-11-04T23:00:00Z\n  max: 2026-11-05T01:00:00Z\n  step: 60\n',
            lambda v: v.endswith(':00Z') and '2026-11-04T23:00:00Z' <= v <= '2026-11-05T01:00:00Z',
            80,
        )
        seen = self.check(
            'v:\n  type: timestamp\n  min: 2026-03-01\n  max: 2026-03-10\n  step: 86400\n'
            '  format: "%Y-%m-%d"\n  prohibited: ["2026-03-05"]\n',
            lambda v: re.fullmatch(r'2026-03-(0[1-9]|10)', v) and v != '2026-03-05',
            9,
        )
        self.assertEqual(len(seen), 9)
        # An offset is converted to UTC.
        self.assertEqual(
            one('v:\n  type: timestamp\n  min: "2026-01-01T05:30:00+05:30"\n  max: "2026-01-01T05:30:00+05:30"\n'),
            '2026-01-01T00:00:00Z',
        )

    def test_values_are_safe_for_the_training_service(self) -> None:
        text = (
            'a:\n  type: int\n  min: 0\n  max: 99999\n'
            'b:\n  type: hex\n  length: 40\n'
            'c:\n  type: pattern\n  pattern: "x-{a:20}"\n'
            'd:\n  type: timestamp\n  min: 2020-01-01\n  max: 2030-01-01\n'
        )
        for seed in SEEDS:
            for value in values_for(text, seed).values():
                self.assertFalse(set(value) & set('$\\"\n\r\t'), value)

    def test_same_type_twice_differs(self) -> None:
        text = 'a:\n  type: hex\n  length: 16\nb:\n  type: hex\n  length: 16\n'
        for seed in SEEDS:
            values = values_for(text, seed)
            self.assertNotEqual(values['a'], values['b'])

    def test_bad_declarations_fail_with_the_variable_name(self) -> None:
        bad = {
            'int without range': 'v:\n  type: int\n',
            'int with text range': 'v:\n  type: int\n  min: a\n  max: 5\n',
            'int min above max': 'v:\n  type: int\n  min: 9\n  max: 5\n',
            'int all prohibited': 'v:\n  type: int\n  min: 1\n  max: 2\n  prohibited: [1, 2]\n',
            'hex zero length': 'v:\n  type: hex\n  length: 0\n',
            'hex bad case': 'v:\n  type: hex\n  case: mixed\n',
            'choice without values': 'v:\n  type: choice\n',
            'choice empty list': 'v:\n  type: choice\n  values: []\n',
            'choice all prohibited': 'v:\n  type: choice\n  values: [a]\n  prohibited: [a]\n',
            'choice with a dollar': 'v:\n  type: choice\n  values: ["pa$$word", ok]\n',
            'choice with a backslash': 'v:\n  type: choice\n  values: ["a\\\\b", ok]\n',
            'choice with a bare boolean': 'v:\n  type: choice\n  values: [yes, no]\n',
            'pattern missing': 'v:\n  type: pattern\n',
            'pattern without placeholder': 'v:\n  type: pattern\n  pattern: fixed-value\n',
            'pattern unknown class': 'v:\n  type: pattern\n  pattern: "a{z:3}"\n',
            'pattern bad count': 'v:\n  type: pattern\n  pattern: "a{d:0}"\n',
            'pattern stray brace': 'v:\n  type: pattern\n  pattern: "a{d:2}}"\n',
            'pattern with a dollar': 'v:\n  type: pattern\n  pattern: "${d:2}"\n',
            'timestamp without range': 'v:\n  type: timestamp\n',
            'timestamp not a date': 'v:\n  type: timestamp\n  min: soon\n  max: later\n',
            'timestamp min after max': 'v:\n  type: timestamp\n  min: 2026-02-01\n  max: 2026-01-01\n',
            'timestamp bad step': 'v:\n  type: timestamp\n  min: 2026-01-01\n  max: 2026-02-01\n  step: 0\n',
        }
        for label, text in bad.items():
            with self.subTest(label), self.assertRaisesRegex(VariableError, "APG variable 'v'"):
                one(text)


class MacType(ValueChecker):
    def test_mac(self) -> None:
        self.check('v:\n  type: mac\n', lambda v: re.fullmatch(r'02(:[0-9a-f]{2}){5}', v), 300)
        self.check('v:\n  type: mac\n  prefix: "02:00:5e"\n', lambda v: re.fullmatch(r'02:00:5e(:[0-9a-f]{2}){3}', v), 290)
        self.check(
            'v:\n  type: mac\n  prefix: "0A-1B"\n  separator: "-"\n  case: upper\n',
            lambda v: re.fullmatch(r'0A-1B(-[0-9A-F]{2}){4}', v),
            300,
        )
        self.check('v:\n  type: mac\n  prefix: ""\n  separator: ""\n', lambda v: re.fullmatch(r'[0-9a-f]{12}', v), 300)
        text = 'v:\n  type: mac\n  prefix: "02:00:5e:10:00"\n  prohibited: ["02:00:5e:10:00:50", "02:00:5e:10:00:90"]\n'
        self.check(text, lambda v: v.startswith('02:00:5e:10:00:') and v[-2:] not in ('50', '90'), 100)

    def test_mac_bad_declarations(self) -> None:
        for text in (
            'v:\n  type: mac\n  prefix: "02:00:5e:10:00:80"\n',
            'v:\n  type: mac\n  prefix: "zz"\n',
            'v:\n  type: mac\n  separator: "/"\n',
            'v:\n  type: mac\n  case: mixed\n',
        ):
            with self.subTest(text), self.assertRaisesRegex(VariableError, "APG variable 'v'"):
                one(text)


class Exclusions(TestCase):
    """prohibited_ranges, prohibited_patterns and different_from, on old and new types."""

    def test_prohibited_ranges(self) -> None:
        cases = {
            'v:\n  type: int\n  min: 1\n  max: 100\n  prohibited_ranges: [[3, 98]]\n': {'1', '2', '99', '100'},
            'v:\n  type: port\n  min: 8000\n  max: 8100\n  prohibited_ranges: [[8001, 8099]]\n': {'8000', '8100'},
            'v:\n  type: ip\n  min: 10.0.0.1\n  max: 10.0.0.20\n  prohibited_ranges: [[10.0.0.3, 10.0.0.19]]\n': {
                '10.0.0.1',
                '10.0.0.2',
                '10.0.0.20',
            },
            'v:\n  type: timestamp\n  min: 2026-03-01\n  max: 2026-03-10\n  step: 86400\n  format: "%Y-%m-%d"\n'
            '  prohibited_ranges: [[2026-03-02, 2026-03-09]]\n': {'2026-03-01', '2026-03-10'},
        }
        for text, allowed in cases.items():
            self.assertEqual({one(text, seed) for seed in SEEDS}, allowed, text)

    def test_prohibited_patterns(self) -> None:
        text = 'v:\n  type: username\n  prohibited_patterns: [".*[aeiou].*[aeiou].*", "root|admin"]\n'
        for seed in SEEDS:
            self.assertLess(len(re.findall('[aeiou]', one(text, seed))), 2)
        text = 'v:\n  type: pattern\n  pattern: "k-{d:2}"\n  prohibited_patterns: ["k-[0-8]."]\n'
        self.assertEqual({one(text, seed) for seed in SEEDS}, {f'k-9{d}' for d in range(10)})

    def test_different_from(self) -> None:
        text = 'a:\n  type: int\n  min: 1\n  max: 3\nb:\n  type: int\n  min: 1\n  max: 3\n  different_from: a\n'
        text += 'c:\n  type: int\n  min: 1\n  max: 3\n  different_from: [a, b]\n'
        for seed in SEEDS:
            values = values_for(text, seed)
            self.assertEqual(sorted(values.values()), ['1', '2', '3'])

    def test_no_exclusions_means_unchanged_values(self) -> None:
        plain = 'a:\n  type: port\n  min: 2000\n  max: 9000\nb:\n  type: username\n'
        with_unused = 'a:\n  type: port\n  min: 2000\n  max: 9000\n  prohibited_ranges: [[1, 5]]\nb:\n  type: username\n'
        for seed in SEEDS:
            self.assertEqual(values_for(plain, seed), values_for(with_unused, seed))

    def test_bad_exclusions(self) -> None:
        bad = {
            'ranges on a text type': 'v:\n  type: password\n  prohibited_ranges: [[1, 2]]\n',
            'range not a pair': 'v:\n  type: int\n  min: 1\n  max: 9\n  prohibited_ranges: [5]\n',
            'range low above high': 'v:\n  type: int\n  min: 1\n  max: 9\n  prohibited_ranges: [[5, 2]]\n',
            'range bound of wrong kind': 'v:\n  type: ip\n  prohibited_ranges: [[a, b]]\n',
            'bad regex': 'v:\n  type: hex\n  prohibited_patterns: ["("]\n',
            'different_from unknown': 'v:\n  type: hex\n  different_from: nobody\n',
            'everything excluded': 'v:\n  type: int\n  min: 1\n  max: 9\n  prohibited_ranges: [[1, 9]]\n',
        }
        for label, text in bad.items():
            with self.subTest(label), self.assertRaisesRegex(VariableError, "APG variable 'v'"):
                one(text)
        with self.assertRaisesRegex(VariableError, "APG variable 'b'"):
            values_for('b:\n  type: hex\n  different_from: a\na:\n  type: hex\n', 1)


class RelativeTo(TestCase):
    def test_int_offset(self) -> None:
        text = 'a:\n  type: int\n  min: 100\n  max: 200\nb:\n  type: int\n  relative_to: a\n  min: -5\n  max: -1\n'
        offsets = set()
        for seed in SEEDS:
            values = values_for(text, seed)
            offsets.add(int(values['b']) - int(values['a']))
        self.assertEqual(offsets, {-5, -4, -3, -2, -1})

    def test_timestamp_offset(self) -> None:
        text = (
            'first:\n  type: timestamp\n  min: "2026-11-04T19:30:00Z"\n  max: "2026-11-04T23:45:00Z"\n'
            'later:\n  type: timestamp\n  relative_to: first\n  min: 60\n  max: 900\n  step: 60\n  format: "%H:%M:%S"\n'
            'last:\n  type: timestamp\n  relative_to: later\n  min: 1\n  max: 1\n'
        )
        for seed in SEEDS:
            values = values_for(text, seed)
            first = datetime.strptime(values['first'], '%Y-%m-%dT%H:%M:%SZ')
            last = datetime.strptime(values['last'], '%Y-%m-%dT%H:%M:%SZ')
            gap = (last - first).total_seconds() - 1
            self.assertTrue(60 <= gap <= 900 and gap % 60 == 0, values)
            self.assertEqual(values['later'], datetime.fromtimestamp(last.timestamp() - 1).strftime('%H:%M:%S'))

    def test_bad_references(self) -> None:
        bad = {
            'unknown': 'v:\n  type: int\n  relative_to: nobody\n  min: 1\n  max: 2\n',
            'other type': 'a:\n  type: hex\nv:\n  type: int\n  relative_to: a\n  min: 1\n  max: 2\n',
            'timestamp offsets not numbers': (
                'a:\n  type: timestamp\n  min: 2026-01-01\n  max: 2026-01-02\n'
                'v:\n  type: timestamp\n  relative_to: a\n  min: 2026-01-01\n  max: 2026-01-02\n'
            ),
        }
        for label, text in bad.items():
            with self.subTest(label), self.assertRaisesRegex(VariableError, "APG variable 'v'"):
                values_for(text, 1)
