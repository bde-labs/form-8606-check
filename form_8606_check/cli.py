from __future__ import annotations

import argparse
import json
import sys

from .calculator import FOOTER, evaluate
from .schema import load


def main() -> int:
    # Schema-accepted years are unbounded integers; lift CPython's int-to-str
    # digit limit while rendering so every accepted year serializes (restored after).
    get_limit = getattr(sys, 'get_int_max_str_digits', None)
    previous = get_limit() if get_limit else None
    if get_limit:
        sys.set_int_max_str_digits(0)
    try:
        return run()
    finally:
        if get_limit:
            sys.set_int_max_str_digits(previous)


def run() -> int:
    parser = argparse.ArgumentParser(prog='form_8606_check', allow_abbrev=False)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--whole-dollars', action='store_true')
    parser.add_argument('files', nargs='+', metavar='FILE.json')
    args = parser.parse_args()
    try:
        inputs = [(path, load(path)) for path in args.files]
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        print(f'input error: {exc}', file=sys.stderr)
        return 2
    files = [evaluate(path, forms, args.whole_dollars) for path, forms in inputs]
    code = int(any(form['errors'] for file in files for form in file['forms']))
    lines = []
    if args.json:
        lines.append(json.dumps({'whole_dollars': args.whole_dollars, 'files': files, 'exit_code': code, 'footer': FOOTER}))
    else:
        for file in files:
            for finding in file['findings']:
                lines.append(f"{finding['file']}:{finding['year']} {finding['check_id']} {finding['severity']}: {finding['message']}")
            for form in file['forms']:
                values = ' '.join(f"{key}={value if value is not None else 'skipped'}" for key, value in form['computed'].items())
                lines.append(f"{file['file']}:{form['year']} summary: status={form['status']} errors={form['errors']} warnings={form['warnings']} {values}")
        lines.append(FOOTER)
    # Render everything before writing so a late failure cannot leave partial stdout.
    sys.stdout.write('\n'.join(lines) + '\n')
    return code
