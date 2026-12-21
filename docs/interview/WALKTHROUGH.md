# Walk-through of the checker core

Four files under `src/addsup/verify/`, in the order a claim travels through them. Read the
file next to each section; line numbers drift, names do not.

## 1. `claims.py`: what a claim and a verdict are

A `Claim` is one number in a text bound to what it states: company, metric, period, the
value as written (`written`, a string, so that "27.0" and "27" stay different), a `Scale`
(one, thousand, million, billion), a unit, a `Kind` (a level, a percent change, a ratio)
and optionally the basis the writer asked for (`BasisRequest`: first reported or
restated).

A `Verdict` is one of three `Status` values with one `Reason`:

- `verified`, reason `match`, with the fact it matched, its basis, the tolerance used.
- `contradicted`, with the fact it should have matched and why it did not:
  `value_mismatch`, `wrong_basis` (it matches the other basis), `mixed_basis` (it matches
  only a mix of operands from two bases), `value_of_other_fact` (it is the value of
  another fact: another scale, period or metric).
- `not_checkable`: unknown company or metric, bad period, unit mismatch, no fact, not yet
  filed at the as-of time, a suspect filed value.

Point to make: the checker reports and never rewrites a number. A contradicted verdict
carries the filed value; changing the text is the writer's job.

## 2. `tolerance.py`: when two numbers are the same

A written number has a precision: "27.2" means 27.15 to 27.25. The tolerance is half a
unit of the last significant written digit, times the scale, plus a small relative term
for the fact's own rounding. Trailing zeros of a whole number are not significant: "700"
is rounded to hundreds, "27 billion" to billions. Percentages work the same way in
percentage points.

Hard case: "27 billion" against a filed 27,200,000,000 verifies (half a billion of
room), while "27.0 billion" does not (half of 0.1 billion of room). Drill 2 breaks this.

## 3. `resolve.py`: which filed values a claim could mean

`Resolver(store, cik, as_of)` sees only rows visible at the as-of time (the acceptance
time; for a missing acceptance time the end of the filing day in New York, which is never
too early). It labels periods with the company's own fiscal calendar, learned from its
10-K filings; without one, a year that ends in the first seven days of January belongs to
the year before (drill 3).

An `Expr` is a value computed from one or more fact histories: a level read directly, a
fourth quarter as the year minus nine months, a growth rate, a margin. `candidates(expr)`
replays time: at each moment a new version became public it takes the latest version of
every operand. That gives the *consistent* candidates; the first is `first_reported`, the
last `restated`, a single one `only_version`. Every other combination of operand versions
is *mixed*. Suspect versions (edgar-pit's rule: a version that differs from the first by
more than 0.5% is a restatement; share and per-share units adjust for splits at near-whole
ratios) are left out of both lists.

## 4. `match.py`: the decision

`Checker.check(claim, as_of, basis)`:

1. Resolve the company, parse the period, pick the basis wanted (the claim's own, else the
   caller's).
2. Derived values and percent changes go to `derive.py`; levels continue.
3. Unknown metric or wrong unit: not checkable. No visible fact: `not_yet_filed` with an
   as-of time, else `no_fact`. Nothing after the as-of time is ever consulted.
4. `judge_level`: compute consistent and mixed candidates; `matches` are the consistent
   ones within tolerance. `pick` chooses the target: with a basis wanted, the first or the
   last consistent candidate (drill 4 swaps them); without, the latest match.
5. A hit is `verified`. Otherwise `contradicted`, refined in order: `wrong_basis` if it
   matches the other basis, `mixed_basis` if it matches a mix, `not_checkable` if it
   matches a suspect value, `value_of_other_fact` if `find_other_fact` finds its value
   elsewhere (same fact at another scale, same metric in another period, another metric in
   the same period, then anything else), else `value_mismatch`.

The order in step 5 is a design choice worth defending: the most specific explanation
wins, and a suspect filed value never makes a claim wrong.

## Three cases to work through by hand

These are the agent's picks; the owner writes their own three (H6).

1. EPS after a ten-for-one split: the demo company EXMP filed 16.8 for fiscal 2024 and
   later 1.68. "16.80" verifies as first reported; with `--basis restated` it is
   `wrong_basis`.
2. A fourth quarter nobody filed: Q4 = year minus nine months. If the year was restated
   but the nine months were not, some combinations are mixed.
3. An as-of date before the 10-K: the verdict is `not_yet_filed`, even though the snapshot
   holds the answer.
