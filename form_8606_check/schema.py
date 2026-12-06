from __future__ import annotations

import json
import re
from typing import Any

REQUIRED = {'year', 'line1', 'line2', 'line4', 'line7', 'line8', 'stated'}
COMPONENTS = {'ira_value_dec31', 'outstanding_rollovers', 'repayments'}
ALLOWED = REQUIRED | COMPONENTS | {'line6', 'prior_line14', 'prior_line15c_worksheet_line6', 'line15c_worksheet_line5'}
STATED = {'line3', 'line4', 'line5', 'line6', 'line9', 'line10', 'line11', 'line12', 'line13', 'line14', 'line15a', 'line15c', 'line16', 'line17', 'line18'}


def parse_integer(value: str) -> int:
    negative = value.startswith('-')
    digits = value[1:] if negative else value
    result = 0
    for start in range(0, len(digits), 9):
        chunk = digits[start:start + 9]
        result = result * 10**len(chunk) + int(chunk)
    return -result if negative else result


def amount(value: Any) -> int:
    if type(value) is int and value >= 0:
        return value * 100
    if isinstance(value, str) and re.fullmatch(r'[0-9]+(?:\.[0-9]{1,2})?', value):
        whole, _, decimal = value.partition('.')
        return parse_integer(whole) * 100 + int((decimal + '00')[:2])
    raise ValueError('invalid dollar amount')


def load(path: str) -> list[dict[str, Any]]:
    def reject_constant(value: str) -> None:
        raise ValueError('invalid JSON constant: ' + value)

    with open(path, encoding='utf-8') as stream:
        data = json.load(stream, parse_constant=reject_constant, parse_int=parse_integer)
    if not isinstance(data, dict) or set(data) != {'forms'} or not isinstance(data['forms'], list) or not data['forms']:
        raise ValueError('expected an object containing a non-empty forms list')
    forms = []
    years = set()
    for raw in data['forms']:
        if not isinstance(raw, dict) or not REQUIRED <= raw.keys() or raw.keys() - ALLOWED:
            raise ValueError('invalid form keys')
        year = raw['year']
        if type(year) is not int or year < 2000 or year in years:
            raise ValueError('invalid or duplicate year')
        years.add(year)
        if 'line6' not in raw and not COMPONENTS <= raw.keys():
            raise ValueError('missing line6 components')
        stated = raw['stated']
        if not isinstance(stated, dict) or stated.keys() - STATED:
            raise ValueError('invalid stated keys')
        form = {'year': year, 'stated': {}}
        for key, value in raw.items():
            if key not in ('year', 'stated'):
                form[key] = amount(value)
        for key, value in stated.items():
            if key == 'line10':
                if not isinstance(value, str) or not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', value):
                    raise ValueError('invalid stated line10')
                form['stated'][key] = value
            else:
                form['stated'][key] = amount(value)
        forms.append(form)
    return sorted(forms, key=lambda form: form['year'])
