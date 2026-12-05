# hecm-proceeds-check

Recheck made-up FHA HECM quotes for claim amount, principal limit, and upfront costs.

[![Checks](https://github.com/bde-labs/hecm-proceeds-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/hecm-proceeds-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing. Pass a file on your machine.
uvx --from git+https://github.com/bde-labs/hecm-proceeds-check hecm-proceeds-check path/to/quote.json

# Or install as a CLI command, then pass a local file
pipx install git+https://github.com/bde-labs/hecm-proceeds-check
hecm-proceeds-check path/to/quote.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/hecm-proceeds-check.git && cd hecm-proceeds-check
python3 -B -m hecm_proceeds_check samples/ok_arm_traditional.json
```

`uvx` and `pipx` do not ship the bundled samples. Pass a file that already exists on your machine. After you clone the repository, the bundled sample prints:

```
samples/ok_arm_traditional.json: mca-limit info: expected MCA 500000.00: lowest appraisal 500000.00, limit 1249125.00 for case-number year 2026
samples/ok_arm_traditional.json: plf-lookup info: expected rate 5.750, age 70 (completed 70, next birthday in 278 days), factor 0.427, principal limit 213500.00
samples/ok_arm_traditional.json: upfront-costs info: expected IMIP 10000.00 (2% of MCA), origination fee cap 6000.00
samples/ok_arm_traditional.json: first-year-limit info: mandatory obligations 70000.00, expected initial disbursement limit 128100.00
samples/ok_arm_traditional.json: loc-growth info: expected line of credit 106697.19 after 12 months at (note rate 6.000 + 0.50) / 12 per month
files: 1, errors: 0, warnings: 0
```

An offline recheck of made-up FHA reverse-mortgage (HECM) quotes. It reads one JSON quote per file and recomputes the figures the quote says are right: the maximum claim amount (MCA), the principal limit factor (PLF) lookup and principal limit, the upfront mortgage insurance premium (IMIP) and origination-fee cap, the first-year initial disbursement limit, and line-of-credit growth. It is a teaching and regression aid on made-up data, not a HUD-approved calculator and not financial or legal advice. No real borrowers; no network.

## Run

    python3 -B -m hecm_proceeds_check [--json] FILE...
    bash check

Exit 0 when no finding is an error, 1 when any is, 2 for bad input or usage: invalid JSON, an unknown program, an expected rate below 3.000 or off the table's 1/8 grid while rounding is off, a borrower under 62, or a needed factor row or limit row missing from the committed tables. Rates are percent strings, money is a decimal string, and a stated value of null means not stated. See the samples folder.

## Committed tables

- limits.json: the MCA limit by case-number year. 2026 is 1,249,125 (HUD ML 2025-22). 2027 is 1,283,100 (150% of the FHFA 2027 baseline of 855,400) and stays confirmed: false until HUD publishes its letter.
- plf_excerpt.csv: age, rate and factor rows copied from HUD's public principal limit factor table (case numbers on or after 2 Oct 2017) for the ages and rates the tests and samples use. HUD says the table may be copied into tools. A needed row that is not in the excerpt exits 2.

## Checks

1. mca-limit: the lesser of the lowest appraised value, the sales price (HECM for Purchase) and the limit for the case-number year. A warning when the limit row is unconfirmed, and when the case-number and closing dates fall in different years (the CFR text keys the limit to closing, the HUD letters to the case number).
2. plf-lookup: expected rate is the note rate (fixed) or index plus margin (adjustable), rounded to the nearest 1/8 only when round_expected_rate is true (rounding is optional under the Handbook; a tie goes up). Age is completed years at closing, plus 1 when the next birthday is less than 183 days away. Principal limit is MCA times the factor. A wrong stated figure also names the other rounding or age choice that would reproduce it.
3. upfront-costs: IMIP is 2% of the MCA (ML 2017-12; 24 CFR 206.105(c) still describes the older disbursement-based premium). The origination fee may not exceed the greater of 2,500 or 2% of the first 200,000 plus 1% above, never more than 6,000. A stated IMIP equal to 2% of the principal limit gets an info line.
4. first-year-limit: mandatory obligations (IMIP, origination fee, other closing costs, lien payoff, purchase price due), then the lesser of the greater of 60% of the principal limit and obligations plus 10% of it, and the principal limit less the LESA for later years and the servicing fee set-aside. An info line when obligations exceed 50% of the principal limit.
5. loc-growth: a line of credit grows by (note rate + 0.50) / 12 per month, compounded monthly, with cents rounded at the end.

Sources: 24 CFR part 206, HUD Mortgagee Letters 2025-22 and 2017-12, HUD Handbook 4000.1 section II.B, and HUD's principal limit factor table.

Out of scope: LESA sizing (taken as input), term or tenure payment plans, servicing statements, SOFR-indexed expected rates, proprietary or jumbo reverse mortgages, counseling.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/hecm-proceeds-check/issues) or start a [discussion](https://github.com/bde-labs/hecm-proceeds-check/discussions). Run `bash check` from the repository root to verify all tests offline.
