---
name: addsup
description: >-
  Check company figures (revenue, net income, EPS, cash and the other filed metrics of US
  listed companies) against what the company filed with the SEC, using the addsup CLI.
  Use it before writing or after drafting any text that states a company's reported
  numbers, and to look up a figure's filed history (first reported, restated, split
  adjusted). It does not give investment advice.
---

# AddsUp: check company figures against SEC filings

AddsUp reads the XBRL facts that companies file with the SEC and checks numbers written in
text against every filed version of the figure. Each number gets one verdict: `verified`,
`contradicted` or `not_checkable`, with the filing (accession number, form, filing date)
it was checked against.

Install once: `pip install addsup` (or `uvx addsup ...`). The facts come from a snapshot
directory (`--snapshot <dir>` or `$ADDSUP_SNAPSHOT`); `--snapshot demo` gives three
invented companies for trying it out.

## Look a figure up before writing it

```bash
addsup facts EXMP FY2024 --json              # the ten metrics for one period
addsup history EXMP eps_diluted FY2024 --json  # every filed version, with its filing
```

Copy numbers from the output; do not retype them from memory. When a figure has a
restatement or a split, `history` lists each version with its basis (`first_reported`,
`restated`). Say which one you mean.

## Check a draft

```bash
addsup verify --file draft.md --company EXMP --period FY2024 --json
addsup verify "EXMP's diluted EPS for fiscal 2024 was \$16.80." --markdown
```

Read the verdicts:

- `verified`: the number matches a filed value within half a unit of its last digit.
- `contradicted`: no filed version matches. The verdict gives the filed value and the
  reason (`value_mismatch`, `wrong_basis`, `value_of_other_fact`, ...). Fix the
  number from the filed value, then run the check again.
- `not_checkable`: the number is not bound to a filed metric (a forecast, a ratio the
  filings do not give, an unclear period). Leave it, reword it, or name the period.

For an as-of view (what was filed by a date), add `--as-of 2025-06-30`.

## Rules

- Never change a number the check verified; never invent a source.
- Report contradicted numbers to the user with the filed value and its accession number.
- AddsUp states what companies filed. It gives no opinion on whether to buy, sell or hold
  anything, and neither should text written with it.
