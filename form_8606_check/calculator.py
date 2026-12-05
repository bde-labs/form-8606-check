from __future__ import annotations

from fractions import Fraction
from typing import Any

FOOTER = 'not tax advice; not checked: deductibility, income limits, Part III, qualified disaster distributions (line 15b)'
LINES = ('line3', 'line5', 'line6', 'line9', 'line10', 'line11', 'line12', 'line13', 'line14', 'line15a', 'line15c', 'line16', 'line17', 'line18')


def rounded(value: Fraction, places: int = 0) -> int:
    q, rem = divmod(value.numerator * 10**places, value.denominator)
    return q + (rem * 2 >= value.denominator)


def decimal_string(value: int, places: int) -> str:
    chunks = []
    while value >= 1_000_000_000:
        value, remainder = divmod(value, 1_000_000_000)
        chunks.append(f'{remainder:09d}')
    digits = str(value) + ''.join(reversed(chunks))
    if not places:
        return digits
    digits = digits.zfill(places + 1)
    return digits[:-places] + '.' + digits[-places:]


def ratio_fraction(raw: str) -> Fraction:
    whole, _, fractional = raw.partition('.')
    digits = whole + fractional
    value = 0
    for start in range(0, len(digits), 9):
        chunk = digits[start:start + 9]
        value = value * 10**len(chunk) + int(chunk)
    return Fraction(value, 10**len(fractional))


def display(cents: int, whole: bool = False) -> str:
    if whole:
        return decimal_string(rounded(Fraction(cents, 100)), 0)
    return decimal_string(cents, 2)


def unit(cents: int, whole: bool) -> int:
    return rounded(Fraction(cents, 100)) if whole else cents


def capped(q: Fraction, places: int) -> Fraction:
    return min(Fraction(1), Fraction(rounded(q, places), 10**places))


def evaluate(path: str, forms: list[dict[str, Any]], whole: bool) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    internal: list[dict[str, Any]] = []

    def add(year: int, check: str, severity: str, message: str) -> None:
        findings.append({'file': path, 'year': year, 'check_id': check, 'severity': severity, 'message': message})

    for form in forms:
        year, stated = form['year'], form['stated']
        line3 = form['line1'] + form['line2']
        line6 = form.get('line6')
        if line6 is None:
            line6 = max(0, form['ira_value_dec31'] + form['outstanding_rollovers'] - form['repayments'])
        skip = form['line7'] == 0 and form['line8'] == 0
        values: dict[str, Any] = {'line3': line3}

        def compare(key: str, expected: int, check: str) -> None:
            if key in stated and unit(stated[key], whole) != unit(expected, whole):
                add(year, check, 'error', f'{key}: expected {display(expected, whole)}, stated {display(stated[key], whole)}')

        def line15c_from_worksheet(line15a: int) -> int:
            # Line 15c is line 15a unless the current-year Line 15c Worksheet
            # applies (e.g. repaid qualified distributions); then its line 5 is
            # entered on line 15c and can be less than line 15a.
            if 'line15c_worksheet_line5' not in form:
                return line15a
            worksheet = form['line15c_worksheet_line5']
            if unit(worksheet, whole) > unit(line15a, whole):
                add(year, 'part1-arithmetic', 'error', f'line15c_worksheet_line5 exceeds line15a: expected at most {display(line15a, whole)}, stated {display(worksheet, whole)}')
            return worksheet

        compare('line3', line3, 'part1-arithmetic')
        sensitivity = None
        if skip:
            for key in ('line4', 'line5', 'line6', 'line9', 'line10', 'line11', 'line12', 'line13'):
                if key in stated:
                    add(year, 'part1-arithmetic', 'error', f'{key} must be absent when line7 and line8 are zero')
            if line6 == 0 and 'line10' in stated:
                add(year, 'ratio', 'error', 'line9 is 0.00; cannot divide by zero')
            values.update({key: None for key in ('line5', 'line6', 'line9', 'line10', 'line11', 'line12', 'line13')})
            values.update({'line14': line3, 'line15a': 0, 'line15c': line15c_from_worksheet(0), 'line16': 0, 'line17': 0, 'line18': 0})
        else:
            if unit(form['line4'], whole) > unit(form['line1'], whole):
                add(year, 'part1-arithmetic', 'error', f'line4 exceeds line1: expected at most {display(form["line1"], whole)}, stated {display(form["line4"], whole)}')
            line5 = max(0, line3 - form['line4'])
            line9 = line6 + form['line7'] + form['line8']
            for key, val in [('line4', form['line4']), ('line5', line5), ('line6', line6), ('line9', line9)]:
                compare(key, val, 'part1-arithmetic')
            q = Fraction(line5, line9)
            ratio3, ratio4 = capped(q, 3), capped(q, 4)
            effective = ratio3
            effective_places = 3
            if 'line10' in stated:
                raw = stated['line10']
                places = len(raw.partition('.')[2])
                actual = ratio_fraction(raw)
                expected = capped(q, places) if places >= 3 else ratio3
                if places >= 3 and actual == expected:
                    effective = actual
                    effective_places = places
                else:
                    expected_text = '1.000' if expected == 1 else decimal_string(rounded(expected, max(3, places)), max(3, places))
                    diagnoses = []
                    if actual > 1:
                        diagnoses.append('ratio not capped at 1.000')
                    if places >= 3:
                        for condition, other, diagnosis in (
                            (form['line4'] > 0, Fraction(line3, line9), 'numerator is line 3, should be line 5'),
                            (line6 > 0, Fraction(line5, line6) if line6 else Fraction(0), 'denominator is line 6 only'),
                        ):
                            if condition and actual in (capped(other, places), Fraction(rounded(other, places), 10**places)):
                                diagnoses.append(diagnosis)
                    message = f'line10: expected {expected_text}, stated {raw}'
                    if places < 3:
                        message += '; at least 3 decimal places required'
                    if diagnoses:
                        message += '; ' + '; '.join(diagnoses)
                    add(year, 'ratio', 'error', message)
            vals = [rounded(Fraction(form['line8']) * r) for r in (ratio3, ratio4, min(Fraction(1), q))]
            sensitivity = dict(zip(('line11_3dp', 'line11_4dp', 'line11_unrounded', 'max_diff'), map(display, vals + [max(vals) - min(vals)])))
            add(year, 'ratio', 'info', f'line11 3-place={display(vals[0])}, 4-place={display(vals[1])}, unrounded={display(vals[2])}, largest_diff={display(max(vals) - min(vals))}')
            line11 = rounded(Fraction(form['line8']) * effective)
            line12 = rounded(Fraction(form['line7']) * effective)
            line13 = line11 + line12
            line15a = max(0, form['line7'] - line12)
            values.update({'line5': line5, 'line6': line6, 'line9': line9, 'line10': decimal_string(rounded(effective, effective_places), effective_places), 'line11': line11, 'line12': line12, 'line13': line13, 'line14': max(0, line3 - line13), 'line15a': line15a, 'line15c': line15c_from_worksheet(line15a), 'line16': form['line8'], 'line17': line11, 'line18': max(0, form['line8'] - line11)})
        for key in ('line11', 'line12', 'line13', 'line14', 'line15a', 'line15c'):
            if values[key] is not None:
                compare(key, values[key], 'part1-arithmetic')
        for key in ('line16', 'line17', 'line18'):
            compare(key, values[key], 'part2')
        if not skip and unit(values['line18'], whole) > 0 and 'line15c' in stated and unit(stated['line15c'], whole) > 0:
            add(year, 'part2', 'warning', 'both a taxable conversion and a taxable distribution; the 10% additional tax rules are outside this tool')
        internal.append(values)
        computed = {key: (values[key] if key == 'line10' or values[key] is None else display(values[key], whole)) for key in LINES}
        results.append({'year': year, 'skipped': skip, 'status': 'ok', 'errors': 0, 'warnings': 0, 'computed': computed, 'ratio_sensitivity': sensitivity})

    for index, form in enumerate(forms):
        year = form['year']
        reported = None
        if index:
            prev = forms[index - 1]
            if year == prev['year'] + 1:
                expected = prev['stated'].get('line14', internal[index - 1]['line14']) + form.get('prior_line15c_worksheet_line6', 0)
                if unit(form['line2'], whole) != unit(expected, whole):
                    add(year, 'basis-chain', 'error', f'line2: expected {display(expected, whole)}, stated {display(form["line2"], whole)}')
                    reported = unit(expected, whole)
            else:
                add(year, 'basis-chain', 'info', 'check the last Form 8606 filed')
        if year >= 2025 and 'prior_line14' in form:
            expected = form['prior_line14'] + form.get('prior_line15c_worksheet_line6', 0)
            if unit(form['line2'], whole) != unit(expected, whole) and unit(expected, whole) != reported:
                add(year, 'basis-chain', 'error', f'line2: expected {display(expected, whole)}, stated {display(form["line2"], whole)}')
    for result in results:
        own = [f for f in findings if f['year'] == result['year']]
        result['errors'] = sum(f['severity'] == 'error' for f in own)
        result['warnings'] = sum(f['severity'] == 'warning' for f in own)
        result['status'] = 'error' if result['errors'] else 'ok'
    return {'file': path, 'forms': results, 'findings': findings}
