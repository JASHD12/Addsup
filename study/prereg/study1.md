# Study 1: does the way an LLM answer is produced change how many of its numbers are wrong?

Status: DRAFT by the coding agent (T305), not registered. The owner reads, edits and tags
(`prereg-study1`, H7).

## Question
Under one token cap per answer, with one open-weights model and one read-only tool set,
which ways of producing a written analysis of a US company's reported figures lead to
fewer numbers that contradict the company's filings?

## Prior work (T001, `docs/RELATED_WORK.md`)
The outcome has a close precedent: 2611.04375 checked memos from four agent
configurations against official filings, under one prompt, with no token cap, no checker
loop, no placebo and no numbers by reference. The arm contrasts have precedents on other
tasks: 2612.13402 (vote and discussion on FinQA and TAT-QA, not matched by tokens),
2607.28576 (self-refine against repeated sampling at equal token cost) and 2612.19424 and
2608.19626 (placebo feedback). The report cites them and does not claim to be the first to
measure contradicted numbers in written financial analyses.

## Units and data
- Companies: the 150 US filers of Form 10-K with the highest revenue in the last complete
  fiscal year that have all ten metrics for three years, from the snapshot named in
  `study/companies.csv`. A seeded shuffle (seed 20261221) gives 20 development companies
  and a test pool of 130. The number of test companies is fixed by the size rule below.
- Questions (`study/questions.yaml`): three templates per company (last year's key
  figures; two-year comparison with growth and margins; balance sheet and cash
  generation), plus the restated-history template for companies with a restated or
  split-adjusted figure in the window. A harder set (all quarters including the fourth)
  replaces the main set under the floor rule.
- As-of time: the snapshot's time; nothing accepted later is visible to any code path.

## Model
One open-weights model under Apache-2.0 or MIT with tool calling, pinned by revision
hash, served by us with vLLM on the free GPU. Candidates: `study/models.yaml`. Choice
rule (T301): the largest candidate that completes at least 95% of development answers
with a valid structure inside the cap. Temperature 0 except VS (0.7). 20% of items run
twice (seeded).

## Arms
V0 (template, no model, in no test), V1, V1T, V2, V3, V4, VS (k = 5), V5, V5P, V6, as in
`docs/DESIGN.md`. Each arm gets at most five prompt revisions on development companies,
logged in `study/PROMPT_LOG.md`. Prompts are frozen at the tag.

## Outcome
Per answer: contradicted claims as a share of checkable claims (verified + contradicted),
from the checker at the commit of the tag. Answers without a checkable claim are left out
of the share and counted in the guards.

## Confirmatory family (Holm at 0.05)
1. V3 against V1 (debate). Hypothesis: V3's share is lower.
2. VS against V1 (vote). Hypothesis: VS's share is lower.
3. V5 against V4 (a checker against a review without one). Hypothesis: V5's share is lower.
4. V6 against V1 (numbers by reference). Hypothesis: V6's share is lower.

The first two replicate published results on a new task; the report says so.

## Analysis (`study/analyse.py` at the tag)
- Paired by question. Mean difference in percentage points, 95% interval by a cluster
  bootstrap over companies (10,000 resamples, seed 20261221).
- p-values: exact McNemar test on the answer-level outcome (at least one contradicted
  claim), Holm-corrected over the four contrasts.
- Smallest effect of interest: 2 points. An interval inside (-2, 2) is reported as "no
  difference of 2 points or more".
- Guards with every contrast: required figures stated and verified per answer, share not
  checkable, numbers per answer, valid structure. An arm counts as better only if its
  verified required figures per answer are not lower than the comparison arm's by more
  than 0.5 (registered margin).
- Sensitivity: claim-level logistic model with random intercepts for company and
  question.
- Prediction-powered estimate of the true contradicted share per arm from the owner's
  labels (H8) and the checker's verdicts.

## Exploratory, labelled so
V1T, V2 and V5P against V1; V5P against V5; V3 against VS; the best single draft of VS as
a ceiling; tokens; latency; tokens per verified number; the share of contradicted claims
with the reason `value_of_other_fact`; the restated stratum (`wrong_basis` and
`mixed_basis` shares; confirmatory only if T008 finds at least 25 test companies).

## Rules fixed by the pilot (T303), on development companies only
- Cap: the smallest value of the grid 4,000 / 6,000 / 8,000 / 12,000 / 16,000 / 24,000 /
  32,000 tokens at which V1 completes 95% of development answers, times 3.
- Floor rule: if V1's contradicted share on development data is under 2%, the main run
  uses the harder question set.
- Size rule: the number of test companies, between 50 and 130, that brings the expected
  half-width of the first contrast to 2.5 points or less within the free GPU hours of two
  weeks (60 hours); otherwise the largest number the hours allow, at least 50.
The pilot's record and the three resulting numbers are written here before the tag:

| Decision | Value | Pilot record |
|---|---|---|
| Model and revision | (pilot) | (record path) |
| Cap per answer | (pilot) | (record path) |
| Question set | (pilot) | (record path) |
| Test companies | (pilot) | (record path) |

## Instrument gate (T304), before the main run
Seeded errors (T108), the referee (T110), the outside checks (T111) and the owner's 100
labels (H8): at least 90% of `contradicted` verdicts are right on the labelled sample,
Wilson lower bound. If the gate fails, the study stops and the owner decides (rule 14).

## Deviations
Every deviation goes into `study/DEVIATIONS.md` with date and reason.
