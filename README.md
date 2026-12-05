# form-8606-check

Check synthetic Form 8606 Part I and Part II worksheet arithmetic.

[![Checks](https://github.com/bde-labs/form-8606-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/form-8606-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing. Pass a worksheet on your machine.
uvx --from git+https://github.com/bde-labs/form-8606-check form-8606-check path/to/forms.json

# Or install as a CLI command, then pass a local file
pipx install git+https://github.com/bde-labs/form-8606-check
form-8606-check path/to/forms.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/form-8606-check.git && cd form-8606-check
python3 -B -m form_8606_check samples/valid.json
```

`uvx` and `pipx` do not ship the bundled samples. Pass a file that already exists on your machine. After you clone the repository, `samples/valid.json` exits 0. The run ends with this footer:

```
not tax advice; not checked: deductibility, income limits, Part III, qualified disaster distributions (line 15b)
```

The same file also prints one `summary:` line per year. `samples/valid.json:2020 summary: status=ok errors=0 warnings=0` is the first of those lines.

Add `--json` for JSON output or `--whole-dollars` for whole-dollar comparisons. A missing file argument exits 2.

## Run

An offline engineering demo for synthetic Form 8606 Part I and II worksheets. It checks Form 8606 arithmetic only and is not tax advice. Use made-up numbers only; never enter real return data, SSNs, names, or custodian statements. The IRS form and its instructions govern. The 2026 draft instructions are an early release and can change before final publication.

```
python3 -B -m form_8606_check samples/valid.json
python3 -B -m form_8606_check --json samples/valid.json
python3 -B -m form_8606_check --whole-dollars samples/valid.json
bash check
```

Supply one or more JSON files with a `forms` array; see the samples for the input format. Line 15c defaults to line 15a; if the current-year Line 15c Worksheet applies (for example, after repaying a qualified birth or adoption, emergency, domestic abuse, or terminal illness distribution), supply its line 5 as the optional `line15c_worksheet_line5` amount and it is used as line 15c (it must not exceed line 15a). Exit status is 0 for no errors, 1 for findings with errors, and 2 for invalid input.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/form-8606-check/issues) or start a [discussion](https://github.com/bde-labs/form-8606-check/discussions). Run `bash check` from the repository root to verify all tests offline.
