# cybergoatz-automated-problem-generation-lib

Per-sandbox answer generator for the CyberGoatz platform. It produces the random values
(passwords, ports, IPs, codes, ...) that make every sandbox's training answers different.

This package is a CyberGoatz-maintained fork of CyberRangeCZ's
`backend-automated-problem-generation-lib` (archived upstream). It keeps the existing
`generator` Python import namespace, so existing code keeps working, while publishing the fork
under the separate `cybergoatz-automated-problem-generation-lib` distribution name. On top of
upstream it adds the `int`, `hex`, `choice`, `pattern`, `timestamp` and `mac` types and the
`relative_to`, `prohibited_ranges`, `prohibited_patterns` and `different_from` options
(see below).

## Installation

```bash
pip install cybergoatz-automated-problem-generation-lib
```

## Releasing

Bump `version` in `pyproject.toml`, then push a matching `v<version>` tag. The
`Publish to PyPI` workflow runs the tests, builds, and publishes with PyPI trusted publishing.

---

# Welcome to the generator library's documentation!

---

A generator library is a Python package that generates random data within set restrictions for you. A generator library is a Python package that generates random data within set restrictions for you. When you need to generate random individual values into a game for various players, this library is for you.

---

## Compatibility

It supports only Python 3.6, and the above Python versions may work as well, however it is not guaranteed. 

## Basic Usage

Install with pip:

```pip install cybergoatz-automated-problem-generation-lib```

Use `generator.var_parser()` to parse input variables in the file and then use `generator.var_generator()` to generate directory filled with generated data.

```
from generator.var_generator import generate
from generator.var_parser import parser_var_file

with open("input.yml") as file:
        seed = 1234
        variable_list = parser_var_file(file)
        print(file.read())
        
        # generated_text:
        #    type: text
        #
        #generated_password:
        #    type: password
        #
        #generated_username:
        #    type: username
        #
        #generated_port:
        #    type: port
        
        print(generate(variable_list, seed))
        
        # {'generated_text': 'I always did something i was not ready to do. I think that’s how you grow. When there’s that moment of ', 'generated_password': '6SBI1LEz', 'generated_username': 'persona', 'generated_port': '35608'}

        
```

How to use generator library with CTFd personal plugin?
---
---
To use generated values with individual flags within CTFd, try our generator application that manages all necessary for you. Just follow `README.md` instructions from *Kosc-automated-problem-generation-app*.

How it works
---
---
Generator pkg consists of `var_generator.py` where all required logical functions to generation process can be found, `var_parser.py` which function loads and processes the input data and finally `var_object.py` which stores class `Variable`. 

`var_generator.py` 
---
has function `generator(list_of_Variable)` with one argument that is a list filled with a `Variable` object. The result is that each object of `Variable` has been filled attribute `generated_value` with selected restrictions.

`var_parser.py` 
---
has function `parser_var_file(var_file)` that reads all input data from `var_file` the Python file object and fill them into `Variable` objects that are returned as a list. 

`var_object.py` 
---
has a constructor with all possible attributes that have an impact on the generation process. The only mandatory arguments are name and type.

Supported variable types:
---
---

* **username** - randomly chosen username
* **password** - randomly generated characters
* **port**     - randomly generated number
* **text**     - randomly chosen sentence
* **ip** / **ipv4** - randomly generated IPv4 address

Added in 1.1.0:

* **int**       - whole number between `min` and `max` (inclusive)
* **hex**       - `length` hexadecimal characters (default 8), `case: lower` (default) or `upper`
* **choice**    - one entry of the `values` list
* **pattern**   - text built from `pattern`, where `{class:count}` placeholders are replaced by random characters
* **timestamp** - date or time between `min` and `max`

## How should variable in the input file look like?

---
---
You have to create one input file to set minimal or maximal generated values, set prohibited values for each generated variable.

| keyword / type: | username | password | text | port | IP |
| -------------   |:-----: | :-----:| :----:| :----:| :-----:|
| ***type***      | ✓      | ✓      | ✓     | ✓     | ✓     |
| min             | -      | -      | -     | ✓     | ✓     |
| max             | -      | -      | -     | ✓     | ✓     |
| prohibited      | ✓      | ✓      | -     | ✓     | ✓     |
| challenge_id    | ✓      | ✓      | ✓     | ✓     | ✓     |
| length          | ✓      | ✓      | -     | -     | -     |

***bold*** - required attribute

normal     - optional attribute

### Structure of input file:

      <variable_name>:
         - type: <variable_type>  
            min: <value>
            max: <value>
            length: <value>
            prohibited: [<value>,<value>,...]
            challenge_id: <int>  
    
      <variable_name>:
            ...

#### Attributes:
- min - Minimal value that still can be generated
- max - Maximal value that still can be generated
- length - Number variable of characters   
- prohibited - List of values that are excluded
- challenge_id - ID of the challenge where will be generated flag uploaded 

> NOTE: challenge_id - works only with generator application (Kosc-automated-problem-generation-app)

### Types added in 1.1.0

| type | required | optional |
| --- | --- | --- |
| `int` | `min`, `max` (whole numbers, inclusive) | `prohibited` |
| `hex` | - | `length` (1-512, default 8), `case` (`lower` or `upper`), `prohibited` |
| `choice` | `values` (list of strings or numbers) | `prohibited` |
| `pattern` | `pattern` | `prohibited` |
| `timestamp` | `min`, `max` (ISO 8601 date or time; UTC unless an offset is given) | `step` (seconds, default 1), `format` (strftime, default `%Y-%m-%dT%H:%M:%SZ`), `prohibited` |
| `mac` | - | `prefix` (0 to 5 leading octets, default `"02"`), `separator` (`:`, `-` or empty), `case`, `prohibited` |

Placeholder classes for `pattern`: `d` digits, `l` lowercase letters, `u` uppercase letters, `a` letters and digits,
`A` uppercase letters and digits, `w` lowercase letters and digits, `x` lowercase hex, `X` uppercase hex.

      request_count:
            type: int
            min: 600
            max: 900

      nonce:
            type: hex
            length: 32

      exfil_domain:
            type: choice
            values: [files-relay.example.net, cdn-sync.example.org, updates-portal.test]

      access_key_id:
            type: pattern
            pattern: "AKIA{A:16}"

      attacker_mac:
            type: pattern
            pattern: "02:00:5e:{x:2}:{x:2}:{x:2}"

      first_login:
            type: timestamp
            min: "2026-11-04T23:00:00Z"
            max: "2026-11-04T23:59:59Z"

      removal_date:
            type: timestamp
            min: 2026-03-01
            max: 2026-03-31
            step: 86400
            format: "%Y-%m-%d"

      web_mac:
            type: mac
            prefix: "02:00:5e"

#### A value that depends on an earlier variable

`relative_to: <name>` (types `int` and `timestamp`) makes `min` and `max` offsets from the value of an earlier variable
of the same type: whole numbers for `int`, seconds for `timestamp`.

      first_call:
            type: timestamp
            min: "2026-11-04T19:30:00Z"
            max: "2026-11-04T23:45:00Z"

      key_created:
            type: timestamp
            relative_to: first_call
            min: 600
            max: 1800

      total_lines:
            type: int
            relative_to: matching_lines      # an int declared above
            min: 40
            max: 90

#### Extra exclusions (every type, including username, password, text, port and ip)

| option | meaning |
| --- | --- |
| `prohibited_ranges` | list of `[low, high]` pairs that the value may not fall in (types `int`, `port`, `ip`, `timestamp`) |
| `prohibited_patterns` | list of regular expressions; a value that fully matches one is drawn again |
| `different_from` | name, or list of names, of earlier variables whose value this one must differ from |

      open_port:
            type: port
            min: 10000
            max: 39999
            prohibited_ranges: [[20000, 20999], [27000, 27999]]

      breakglass_user:
            type: username
            prohibited_patterns: ["root|admin.*", ".*test.*"]

      union_count:
            type: int
            min: 31
            max: 110
            different_from: traversal_count

A variable without these options is drawn exactly once, as before, so adding them to one variable does not change the
others. If no value passes the exclusions the generator raises `generator.VariableError`.

Rules for these types:

- A value is always a non-empty string of at most 512 characters, without `$`, backslash, double quote or control
  characters. A declaration that could produce one is rejected.
- A wrong declaration (missing `min`, unknown placeholder class, every value prohibited, ...) raises
  `generator.VariableError` naming the variable, instead of producing an empty or default value.
- An unknown `type` now raises `generator.VariableError` too. Before 1.1.0 it silently gave an empty value.
- Values of the older types are unchanged for every seed (`tests/legacy_values.json` checks this). Each variable is
  seeded by its position in the file, so appending a variable does not change the others; inserting one in the middle does.
