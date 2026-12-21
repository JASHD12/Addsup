# AddsUp design

This is the design section (B3) of the planning pack of 21 December 2026, revision 2, as
the planning session wrote it. "My research" and "I" refer to that planning session. The
referee (T110) is written from this file only. Changes to the design are logged in
`docs/DECISIONS.md` with date and reason; the text below is kept as the starting point.


## Layout

```
src/addsup/
  facts/    sec.py  concepts.py  versions.py  snapshot.py
  verify/   claims.py  extract.py  match.py  derive.py  tolerance.py  report.py
  analyst/  gateway.py  budget.py  tools.py  arms/  prompts/
  linker/   data.py  model.py  train.py  export.py
  serving/  wrapper.py  replay.py  bench.py
  env/      checker_env.py
  mcp_server.py  api.py  cli.py
referee/    second implementation, other source files, no imports from addsup.verify
study/      prereg/  DEVIATIONS.md  PROMPT_LOG.md  companies.csv  questions.yaml
            tasks.py  analyse.py  records/  labels/  seeded/
gpu/        kernel/  run.py          free GPU runs, started from a workflow
action/     action.yml               GitHub Action
skills/     addsup/SKILL.md
web/        static site and installable web app
docs/       RELATED_WORK.md DATA.md DESIGN.md DECISIONS.md GPU_LOG.md REPORT.md
            SERVING.md HOW_THIS_WAS_BUILT.md IDEAS.md WEEKLY.md interview/
```

## Stack

Python 3.12, `uv`, `httpx`, `pydantic`, DuckDB with Parquet, Inspect AI as the
study harness, the official `mcp` SDK (`MCPServer`), FastAPI, `pytest` with `hypothesis`,
`ruff`, `mypy`. Models: PyTorch, `transformers`, `sentence-transformers`, ONNX Runtime.
Serving: vLLM, llama.cpp for comparison. Arms are plain functions over one model gateway;
no agent framework. On PyPI on 20 December: `inspect-ai` 0.3.298, `mcp` 2.4.0, `vllm`
0.35.0, `sentence-transformers` 6.3.0, `onnxruntime` 1.32.0, `trl` 1.20.0, `openenv` 1.1.0,
`kaggle` 2.2.5, `guidellm` 0.9.0, `edgartools` 6.7.0. Read the current documentation of
each before use.

## Data

US companies from the SEC's XBRL "company facts" and "submissions" files, on a
frozen snapshot with a SHA-256 manifest. Known traps, measured on real files by my
research: the fields `fy` and `fp` describe the filing and not the fact (64.6% of annual
rows are comparatives with another year); `frame` sits only on the latest filed row; there
is no rounding, scale or dimension field; the submissions file can mis-state acceptance
times (`edgar-pit` reads the filing header instead).

## Versions

`versions.py` groups rows by company, tag, unit and period and orders them
by acceptance time. A change above 0.5% between versions is a restatement; a change by a
near-whole factor on a per-share value or a share count is a split adjustment (the same
definitions as `edgar-pit`, so the two can be compared). A filed value that differs from
another version of the same period by a factor of 1,000 or 1,000,000, or only in sign, is
marked `suspect` and is never used to contradict a claim.

## Scope of the checker, version 1

Ten metrics: revenue, operating income, net income,
diluted earnings per share, total assets, total liabilities, shareholders' equity,
operating cash flow, cash and equivalents, shares outstanding. Three derived values:
revenue growth, net margin, operating margin. `concepts.py` maps each metric to XBRL tags
with fallbacks; T102 checks them on the snapshot.

## Claim

Company, metric, period, value, unit, scale, kind (level, change in percent,
ratio), basis if the text states one, text span.

## Matching rules

The specification; T104 turns it into tests before any body exists.
- Period: annual facts last 350 to 380 days, quarterly 80 to 100; balance-sheet items are
  instants. A fourth quarter is the year minus the nine-month figure only for flows that
  add up (revenue, operating income, net income, operating cash flow). Never for
  per-share values or share counts. Fiscal years resolve by the company's own year end.
- As-of: only rows accepted on or before the as-of time count.
- Basis: a claim that matches any visible version is `verified`, and the report names the
  basis (`first_reported`, `restated`, `only_version`). When the question or the text
  fixes the basis, a match on the other version is `contradicted` with reason
  `wrong_basis`. Growth and margins have to resolve on one basis; operands from two bases
  give `contradicted` with reason `mixed_basis`.
- Tolerance: a value written with d significant digits matches when the difference is at
  most half a unit of its last written digit plus 0.1% of the fact. Percentages: 0.1 point
  or half a unit of the last written digit, whichever is larger.
- Unit and scale: thousand, million, billion; per-share values; share counts; US dollars
  only in version 1.
- Derived: growth is (a - b) / |b|; a margin is a / revenue; both operands must resolve.
- Verdicts: `verified`, `contradicted`, `not_checkable`, each with a reason code, the fact
  used, its accession number and its basis.
- Wrong place: when a contradicted value matches another fact of the same company among
  the ten metrics (another metric, period or scale), the reason code is
  `value_of_other_fact` and the report names that fact. One audit of analyst agents
  found this to be the most common failure (T001 reads it).
- The checker reports and never rewrites a number. In one published test an automatic
  correction of scale by 100 more than halved the accuracy on a financial question set.

## Nine arms, one token cap per answer, one model, one tool set

Each arm gets at most
five prompt revisions on development companies, logged in `study/PROMPT_LOG.md`.

| Id | Arm | Why it is in the study |
|---|---|---|
| V0 | No model: a template filled from the facts | Reference: the numbers with no LLM at all. In no test |
| V1 | One agent with all tools | Baseline |
| V1T | V1 with the model's thinking mode, same cap | Is thinking a better use of tokens than more agents. Dropped if the model has no such switch |
| V2 | Three specialists and an aggregator | Does splitting the work help |
| V3 | V2 plus one debate round | The claim that debate reduces hallucination |
| V4 | V1 plus one review by a fresh context that sees only the draft and the tools | The strongest second look without a checker |
| VS | Vote: k short V1 drafts at temperature 0.7, the majority value per figure | The baseline every debate study is asked for: the same tokens spent on voting |
| V5 | V1, then the checker; only if it flags something, one revision with its report | What a deterministic checker adds. Circular by construction, so read with the guards |
| V5P | V5 with the verdicts shuffled among the claims | Placebo: does the report's content matter, and what harm does a wrong report do |
| V6 | Numbers by reference: the model writes references to fact rows and derivations, a renderer fills in the figures, decoding is constrained to valid references | Removes typed numbers. What is left is the right number in the wrong place |

Tools for all arms, read-only and as-of: `get_facts` returns raw rows with all versions
(the agent has to pick the right one), `list_filings`, `get_section`, `calc`. Every answer
is prose plus a figures list; a number in the prose that is missing from the list counts
as unlisted. In V6 the list states what each number is meant to be (metric and period),
and the checker tests that against the referenced row, so a reference to the wrong row is
`contradicted`. The grammar of V6 allows digits outside references only in form names,
quarter labels and years.

## Study 1, design
- Companies: the 150 US filers of Form 10-K with the highest revenue in the last complete
  fiscal year that have all ten metrics for three years. A seeded shuffle makes 20
  development companies and a test pool of 130.
- Questions: three templates (last year's key figures; two-year comparison with growth and
  margins; balance sheet and cash generation) and a fourth, restated history, for
  companies with a restated or split-adjusted figure in the window. A harder set is ready
  for the floor rule.
- Model: one open-weights model with tool calling under Apache-2.0 or MIT, pinned by
  revision hash, served by us with vLLM. Rule in T301: the largest candidate that
  completes at least 95% of development answers with a valid structure inside the cap on
  the free GPU. Temperature 0 except VS; 20% of items run twice.
- Size: fixed after the pilot by a written rule: the number of test companies, between 50
  and 130, that brings the expected half-width of the first contrast to 2.5 points or
  less within the free GPU hours of two weeks.
- Outcome: contradicted claims as a share of checkable claims per answer.
- Confirmatory family, Holm-corrected at 0.05: V3 against V1 (debate), VS against V1
  (vote), V5 against V4 (a checker against a review without one), V6 against V1 (by
  reference). The first two replicate published results on a new task (written analyses
  under a token cap), and the report says so. For the last two my research found no
  published counterpart in this form.
- Guards, shown with every contrast: required figures stated and verified per answer,
  share not checkable, numbers per answer. An arm counts as better only if it does not
  state fewer verified required figures than V1 by more than the registered margin.
- Exploratory and labelled so: V1T, V2, V5P, V3 against VS, the best single draft of VS
  as a ceiling, tokens, latency, cost per verified number, the share of contradicted
  claims with the reason `value_of_other_fact`, and the restated stratum (`wrong_basis`
  and `mixed_basis` shares; confirmatory only if T008 finds at least 25 test companies).
- Analysis: paired differences with a cluster bootstrap over companies (10,000 resamples,
  seeded); exact McNemar test on the answer-level outcome; a multilevel logistic model as
  a sensitivity check; smallest effect of interest 2 points, so that a null result can be
  read; a prediction-powered estimate of the true contradicted share per arm from the
  owner's labels and the checker's verdicts.
- Floor rule: if V1's contradicted share on development data is under 2%, the main run
  uses the harder question set. Written into the registration before the tag.
- The instrument is tested before it is trusted (T304): seeded errors, the referee, two
  outside answer sets, the owner's labels. Gate: at least 90% of `contradicted` verdicts
  are right on the labelled sample, with a Wilson interval.

## Study 2, the linker
- Task: given a sentence or a table row with one number masked, and the fact keys of that
  company visible at the as-of time, rank the key (tag, period, unit) that the number
  states. Masked, because the checker needs the link exactly when the number is wrong.
- Data: sentences and table rows with inline XBRL tags from reports of filers outside the
  150. Fields: text, span, tag, period, unit, scale, sign, accession number. Standard tags
  without dimensions in version 1. Train on fiscal years to 2024, test on 2025 and 2026
  and on companies never seen. About 300,000, 20,000 and 20,000 items, published on the
  Hub. My research found no public set that carries period, unit and scale.
- Second test set, free: sentences written by the study's model in arm V6, where every
  number comes from a known fact row.
- Baselines: the checker's own rules, BM25, a public embedding model, a public
  cross-encoder, and the study's open model choosing among 20 candidates.
- Model: a bi-encoder fetches 50 candidates, a cross-encoder ranks them; both start from
  one small public encoder (Ettin, 68M parameters, MIT). Hard negatives of seven kinds:
  right company and wrong year, right number and wrong metric, first reported against
  restated, thousands against millions, quarter against year, similar company name, a row
  from a later filing.
- Registered comparisons: continued masked-language pretraining on filings text, yes or
  no; number-shape tokens, yes or no (two by two, three seeds); and the public 17M encoder
  against a 17M encoder of the same shape that we pretrain from scratch on filings text.
- Win rule: the best trained model beats the best baseline in top-1 accuracy on unseen
  companies by at least 5 points, interval above zero, and answers one item within 150
  milliseconds at the 95th percentile on two CPU cores as ONNX with 8-bit weights. Won: it
  becomes the tie-breaker for free text in `verify_text`, behind a conformal threshold.
  Lost: the rules stay and the result is published as it is.

## Study 3, serving
- Workload: prompts recorded from development companies, replayed in three shapes (one
  company repeated, mixed companies, a burst).
- Comparisons, each with a hypothesis in the registration: (1) precision: 16-bit against
  4-bit AWQ under vLLM and 8, 5 and 4-bit GGUF under llama.cpp, scored on contradicted
  share, exact copies of numbers from tool results, and valid tool calls; (2) capacity: 1
  to 32 parallel requests at three prompt lengths; (3) prefix caching on and off;
  (4) free output against JSON schema against the grammar of arm V6; (5) vLLM against the
  llama.cpp server on the same card and model.
- Measures: time to first token, time between tokens, median, 95th and 99th percentile,
  tokens per second, GPU memory, invalid answers, timeouts, good answers per hour (in
  time and without a contradicted number), cost per 1,000 good answers at a public hourly
  price.
- The wrapper in front of the server is tested for a bounded queue with a plain overload
  answer, deadlines, cancellation that reaches the server, and a restart.
- Limits to state: a T4 is a 2018 card with no bfloat16 and no FP8, so results describe
  this card. One optional run on a newer card inside credits the owner already has (H16).

## Interfaces
- CLI: `addsup facts`, `history`, `verify`, `verify-claims`, `link`, `study run`.
- MCP, five read-only tools with output schemas, titles and read-only hints:
  `resolve_company`, `get_fact`, `get_fact_history`, `verify_claims`, `verify_text`.
  Stateless HTTP (revision 2026-07-28) mounted in the API, and stdio. No sampling, tasks,
  elicitation or OAuth.
- HTTP API on a Docker Space (two CPU cores, free under the owner's plan).
- GitHub Action: checks the figures in Markdown files against a pinned snapshot and writes
  a summary; failing the build is a setting.
- Environment: the checker behind TRL's `environment_factory` contract and as an OpenEnv
  Space. Reward: (verified - contradicted) / max(stated, required), zero if required
  figures are missing.
- Site: first screen is one figure with two true values (expected: NVIDIA's earnings per
  share for fiscal 2024, 11.93 dollars as first reported and 1.19 after the ten-for-one
  split; T008 confirms both from the two filings) and a box to check any text. Then: a
  company's facts with their history; the three studies with intervals; one answer step
  by step; for developers; how this was built. Installs on Android and iOS and shows
  recorded runs offline. Usable at 360 pixels width.

