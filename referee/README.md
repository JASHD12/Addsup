# Referee

A second, independent implementation of the AddsUp numeric claim checker, used to
cross-check the main checker. It was written from `docs/DESIGN.md` (sections "Versions",
"Scope of the checker, version 1", "Claim", "Matching rules") and a task description
alone. Nothing under `src/` or `tests/` was read, and the code never imports `addsup`
(a test in `referee/tests/test_fsds_cli.py` checks this).

## Provenance

Written by a sub-agent of the coding session that wrote the main checker, not in a
separate session. Its instructions were to read `docs/DESIGN.md` only, never `src/` or
`tests/`, and to run no git command. It reports that it opened no file under `src/` or
`tests/`, but that it ran `git status --short` once, which showed it some file names
there. The owner decides whether that is separate enough (`HUMAN_TODO.md`, T110).

## How it differs from the main checker

- **Data source.** The main checker reads the SEC's XBRL "company facts" JSON. The referee
  reads the SEC's quarterly **Financial Statement Data Sets** (`sub.txt`, `num.txt`; one
  folder or `.zip` per quarter, e.g. `2024q1/`), from local files only.
- **Code.** Separate tag table, period logic, version logic and matching code
  (`check.py`), standard library only.

## Use

```
uv run python -m referee.cli --data fsds/ --claims claims.jsonl --as-of 2025-06-01 \
    [--tickers tickers.json] > verdicts.jsonl
```

`--data` is a quarter folder, a quarter zip, or a folder holding several of them; it can be
repeated. Claims are JSON lines with `id, company, metric, period, value, unit, scale, kind,
basis`. Each output line has `id, status, reason, basis, expected, adsh`, plus `fact` (a
description of the fact or derivation used) and `other_fact` (for `value_of_other_fact`).

Files: `fsds.py` (loader), `check.py` (tag table and rules), `cli.py`, `tests/` (pytest on
synthetic data written in `tests/synth.py`).

## Interpretation choices

Where the design was silent or ambiguous, the referee decided as follows.

**Data**
1. Forms read: 10-K, 10-Q, their amendments and transition forms (10-KT, 10-QT). Other
   forms (8-K, 20-F, 40-F, ...) are ignored; a company with only those is `unknown_company`.
2. Only rows with empty `segments` and `coreg` and a standard taxonomy (`version` starting
   `us-gaap/` or `dei/`) are used; a custom-taxonomy row with a standard tag name is ignored.
3. Durations come from `qtrs` (FSDS has no start date): `qtrs=4` stands for an annual fact
   (350 to 380 days), `qtrs=1` for a quarter (80 to 100 days), `qtrs=0` for an instant.
4. `prevrpt` is not used; versions are found by grouping rows across filings instead.
5. US dollars only: facts in other currencies never match the metric's unit (`no_fact`).

**Periods**
6. Fiscal-year labels follow the company's own 10-K filings: the offset between `fy` and the
   year of the period end is the most common one across the company's 10-Ks (`fp = FY`),
   default 0. A year end in early January counts to the previous year (the year of the
   end date minus 14 days), so 52/53-week years keep one label.
7. The end date of fiscal year N is taken from the data: a 10-K period or the end date of
   an annual row within 14 days of the company's `fye` (from its latest 10-K) whose year
   matches. If none exists, it is estimated from `fye` (used only to tell `not_yet_filed`
   from `no_fact`). A change of fiscal year end is not handled.
8. Quarter q of FY N ends at about year end (N-1) + q quarters; the nearest end date found in
   quarterly rows or 10-Q periods within 15 days is used.
9. Fourth quarter: a direct `qtrs=1` row at the year end is preferred; otherwise year minus
   nine months, for revenue, operating income, net income and operating cash flow only.
   Its operands must be on one basis, like growth (otherwise `mixed_basis`). No other
   quarter is derived (a Q2 cash flow from H1 minus Q1 is `no_fact`).

**Tags and versions**
10. Each metric has an ordered tag list (`METRICS` in `check.py`). For each period, the
    first tag with a visible row is used; versions are grouped by tag.
11. Shares outstanding: `CommonStockSharesOutstanding` at the period end; fallback
    `dei:EntityCommonStockSharesOutstanding` of the filing whose period is that end (its own
    date is the later cover date).
12. One version per filing (accession number), ordered by acceptance time, then accession.
13. Basis labels: each version is compared with the first visible one; one that differs by
    more than 0.5% is `restated`. If none does, all versions are `only_version` (even if
    they differ by up to 0.5%). `first_reported` means the first version in the loaded
    quarters, so enough history must be loaded. `restated` means the latest restated one.
14. Split adjustment (near-whole factor of at least 2 on a per-share value or share count)
    counts as a restatement for basis purposes; it is only flagged in `fact`.
15. Suspect: two versions differing by a factor of 1,000 or 1,000,000 (within 0.5%) or only
    in sign. The side with no more agreeing versions than the other is suspect, so with two
    versions both are, with a 2-to-1 split only the lone one. Suspect versions may verify a
    claim but never contradict it; if the value on the claim's basis is suspect, the
    verdict is `not_checkable` / `suspect_fact`.

**Matching**
16. As-of: a date means the end of that day, New York time; a time without offset is New
    York time; `accepted` is read as New York time (filed date, end of day, if missing).
17. Tolerance uses the value as written: the last written digit counts, trailing zeros
    included (`1,200` means +/-0.5), times the scale, plus 0.1% of the fact. Percentages:
    the larger of 0.1 point and half a unit of the last digit; no relative part.
18. Signs are compared as written; a positive claim never matches a negative fact.
19. When several versions match, the verdict names the basis of the latest match.
20. The expected value in a contradiction is on the claim's basis if fixed (first reported:
    the first version; restated: the latest), otherwise the latest non-suspect version (for
    derived values, latest over latest).
21. Reason precedence for a non-match: `wrong_basis` (matches a version on the other basis),
    then `mixed_basis`, then `value_of_other_fact`, then `value_mismatch`.

**Derived values**
22. `revenue_growth`, `net_margin`, `operating_margin` must have kind `change_pct`, `ratio`,
    `ratio`. As a generalisation, `change_pct` on any of the ten metrics is that metric's
    growth, and `ratio` on operating income, net income or operating cash flow is that
    flow over revenue. Other combinations are `unit_mismatch`.
23. Growth compares with the same period of the prior fiscal year (FY N-1, or Q q of FY N-1).
    A zero denominator is `operand_missing`.
24. An `only_version` operand combines with either basis; only first reported against
    restated is mixed. Consequence: the growth a 10-K itself implies (this year first
    reported over last year as restated in it) is `mixed_basis`.

**Wrong place**
25. `value_of_other_fact` is checked for level claims only. It searches every visible row of
    the ten metrics for the company (all tags, all periods including six and nine months,
    all versions) with the same unit, first at the claim's scale, then at the others
    (per-share values: scale one only), skipping zero facts and the claim's own fact at its
    own scale. The first hit is reported in `other_fact`.

**Inputs and outputs**
26. Companies: digits (optionally prefixed `CIK`) are a CIK; otherwise the ticker map
    (case-insensitive; `{"TICKER": cik}` or the SEC's `company_tickers.json` shape).
27. Extra reason codes: `bad_claim` (malformed line, value, kind, scale or basis);
    `unit_mismatch` also covers a kind that does not fit the metric and percentages with a
    scale other than `one`. `not_yet_filed`: rows for the period exist only after the
    as-of time, or the period ends after the as-of date. `operand_missing`: an operand of a
    derived value is missing (if the claim's own period is not yet filed, `not_yet_filed`).
28. `expected` is in base units (dollars, dollars per share, shares), not in the claim's
    scale; percentages in points (rounded to 6 decimals). `adsh` is the filing of the
    matched or expected value; for derived values, of the first operand (the claim's period,
    the numerator, or the full year for a fourth quarter).
