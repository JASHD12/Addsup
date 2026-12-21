# TASKS.md

The task list (T ids). Starting list from the planning pack of 21 December 2026, revision
2. This file wins over the pack from now on. Status: `[ ]` open, `[~]` started or partly
done (the note says what is missing), `[x]` done (the note says what proves it). Scope is
closed until launch (rule 12): new ideas go to `docs/IDEAS.md`.

## M0 Foundations

- [~] T001: Related work, before any code. Read: VeriFin (2608.10213), FinVerify (2611.20423),
  AUDITFLOW (2606.03031), FinVeriQA (2611.25071), Show Your Work (2611.24990) with its
  protocol, "The Cost of Consensus" (2605.00914), AlphaAgents (2508.11152), the
  token-matched vote study on the Hugging Face blog (11 December 2026), self-review
  against repeated sampling (2607.28576), 17 verification designs (2610.34577), symbolic
  references (SymGen, 2311.09188), `edgar-pit`, `crossfoot`, `numaudit`. Read in full,
  because this plan knows them from summaries only: 2612.13402 ("What Do Extra LLM Calls
  Buy?": is any arm matched by tokens, is a checker in the loop), NumTrace (2610.34887:
  its rules for value, binding and support), the EMNLP 2026 papers MoCA-Agent and
  "Verify, Then Argue", the working paper on point-in-time SEC data (SSRN 7415198),
  2612.19424 and 2608.19626 (placebo feedback), 2607.11414 (probes on financial answers),
  and two quantisation studies (ACL Anthology 2025.emnlp-main.479 and
  2026.uncertainlp-main.37). Done when `docs/RELATED_WORK.md` ends with one of: "open",
  "answered by X: we replicate with new factors", "stop and ask".
  Status: 2026-12-21, second pass: every arXiv and ACL item is read in full, and no
    study done in the same form was found. The nearest work is 2611.04375 (finding 8),
    for the owner before H7. SSRN 7415198 is still unread (SSRN refuses automated
    access), so `docs/RELATED_WORK.md` ends with "open".
- [x] T002: Skeleton: `AGENTS.md` with the rules of B2, `TASKS.md`, `HUMAN_TODO.md`,
  `THIRD_PARTY.md`, MIT licence, CI with tests and lint and no secrets.
  Done 2026-12-21: files present; `tests/test_skeleton.py` checks them and that CI uses no
  secret. CI has not run on GitHub yet (first push).
- [~] T003: `docs/DATA.md`: for the SEC, Kaggle, the Hub and each reused project, what the
  terms allow, each with a quoted sentence, a link and the date read.
  Status: 2026-12-21: docs/DATA.md has quotes for the Hub and every reused project.
    Missing: SEC and Kaggle terms (sites not reachable from the agent).
- [~] T004: `scripts/snapshot.py`: at most 5 requests a second; refuses to run without
  `SEC_USER_AGENT`; writes the snapshot with acceptance times and `MANIFEST.json`.
  Status: 2026-12-21: scripts/snapshot.py and addsup.facts.fetch, tested offline
    (tests/test_snapshot_fetch.py: refusal without SEC_USER_AGENT, rate, manifest,
    retries). Not yet run: needs SEC hosts and H2.
- [~] T005: `study/companies.csv`: the 150, the split, the seed, and the list of training
  filers, reproducible from the snapshot.
  Status: 2026-12-21: study/select_companies.py and scripts/select_companies.py, tested
    on fixtures. study/companies.csv waits for the snapshot.
- [x] T006: Name check before the first release (PyPI was free on 20 December).
  Status: 2026-12-21: docs/NAME_CHECK.md (PyPI, Hub, npm free). Trademark registers are
    an owner check; repeat on release day.
- [~] T007: Free GPU path. Workflows `gpu-start.yml` and `gpu-collect.yml` push a Kaggle
  notebook that clones the repository at a commit, runs one script and returns its output
  (`kaggle kernels push` with the T4 accelerator, `status`, `output`, `quota`). Pilot:
  serve the candidate model with current vLLM on one T4 (`--dtype=half`), 1 and 8
  parallel requests. Fallbacks in order: vLLM 0.32.0 with its CUDA 12 wheels; the
  llama.cpp server; Colab by its command line; stop and ask. Done when `docs/GPU_LOG.md`
  holds the card, driver, versions, tokens per second and the quota used.
  Status: 2026-12-21: gpu-start.yml, gpu-collect.yml, gpu/run.py (smoke, vllm-pilot),
    scripts/gpu_log.py. Not run: needs the Kaggle token (H3) and the owner's approval to
    start workflows.
- [~] T008: Count, for the 150 companies and ten metrics, the facts with more than one filed
  version, by kind; the share of verdicts that would flip between first and last filed;
  the 20 clearest examples. It picks the first-screen example and decides whether the
  restated stratum is confirmatory.
  Status: 2026-12-21: study/restatements.py and scripts/count_restatements.py (record +
    docs/RESTATEMENTS.md), tested on fixtures. Waits for the snapshot; the first-screen
    example is confirmed then.

## M1 Facts and checker

- [x] T101: `facts/sec.py`: `facts(cik, tags, as_of)`. Property test: no returned row was
  accepted after the as-of time.
  Status: 2026-12-21: tests/test_facts.py, property test_no_row_after_as_of.
- [~] T102: `facts/concepts.py` and a coverage table. Each metric resolves for at least 95%
  of the 150 companies over three years, or the gap is listed.
  Status: 2026-12-21: concepts.py with fallbacks; scripts/coverage.py measures on a
    snapshot. Needs the real snapshot (T004).
- [x] T103: `verify/claims.py`: `Claim` and `Verdict` models with basis, and their JSON schema.
  Status: 2026-12-21: tests/test_claims.py.
- [x] T104: Tests first, merged before any body: at least 120 table cases (rounding, scale,
  fiscal year ends, fourth quarter, restated value, split, wrong period, sign, per share,
  percent, suspect fact, value of another fact) and properties: a fact written with 2 to
  5 significant digits
  verifies; a value moved beyond the tolerance is contradicted; a verdict does not change
  when filings after the as-of time are added.
  Status: 2026-12-21: 153 table cases and 3 properties, committed before the bodies
    (c3a6ebd).
- [x] T105: Bodies of `versions.py`, `match.py`, `derive.py`, `tolerance.py` (the last one
  only if H15 is not taken).
  Status: 2026-12-21: all tests pass; H15 not taken, tolerance.py written by the agent.
- [x] T106: `verify/extract.py`: `from_figures` (no model) and `from_text` (model with a JSON
  schema, plus a number scan so that every number, also one written out in words, is in
  a claim or listed as unbound).
  Status: 2026-12-21: verify/extract.py (from_figures, from_text_rules without a model,
    from_text with a model under a JSON schema plus the number scan, numbers in words
    with a scale); tests/test_extract.py.
- [x] T107: `verify/report.py` and the CLI.
  Status: 2026-12-21: verify/report.py (text, markdown, JSON) and the CLI: facts,
    history, verify, verify-claims, link; tests/test_cli.py on the demo data. study run
    arrives with T211.
- [~] T108: `study/seeded/`: 1,000 sentences built from facts, half changed in six known ways
  (digit, scale, period, company, basis, sign). Detection and false-alarm rates with
  intervals for our checker, `crossfoot`, `numaudit` and the open model as a judge.
  Status: Code done: study/seeded.py, scripts/seeded.py, adapters for crossfoot and
    numaudit; tests/test_instrument.py. Real run waits for the snapshot (H2/network).
- [~] T109: Labelling sheet for H8, the checker's verdict hidden until the owner has marked.
  Status: Code done: study/labels.py makes sealed sheets and reveals with the Wilson
    gate; labelling waits for the owner (H8).
- [~] T110: `referee/`: written in a separate session from `docs/DESIGN.md` only, on the
  SEC's quarterly statement files; a CI test forbids imports between the two; an
  agreement report on every study claim.
  Status: referee/ built (23 tests on synthetic FSDS data); tests/test_separation.py
    forbids imports both ways; study/agreement.py and scripts/agreement.py make the
    report. Real run waits for the snapshot and FSDS files; provenance waits for the
    owner (HUMAN_TODO).
- [~] T111: Outside checks of the fact layer: agreement with `edgar-pit` on 1,000 random
  queries (company, metric, period, as-of), and with the answer key of Filing-Evidence
  where companies and metrics overlap.
  Status: Code done: study/outside.py compares with edgar-pit exports and Filing-
    Evidence; runs wait for those files and the snapshot.

## M2 Analyst arms

- [x] T201: `analyst/gateway.py` and `budget.py`: one model protocol with two adapters
  (Inspect, OpenAI-compatible endpoint), token cap per answer, content-addressed cache,
  fake model.
  Status: src/addsup/analyst/gateway.py (OpenAI-compatible and Inspect adapters),
    budget.py (cap, cache), fake.py; tests/test_analyst.py.
- [x] T202: `analyst/tools.py`: the four tools.
  Status: src/addsup/analyst/tools.py; as-of and calc tests in tests/test_analyst.py.
- [x] T203: Arms V0 and V1 with the thinking switch (V1T).
  Status: arms/single.py; V1T dropped when the model has no switch (test).
- [x] T204: Arm V2.
  Status: arms/team.py (v2).
- [x] T205: Arm V3.
  Status: arms/team.py (v3).
- [x] T206: Arm V4.
  Status: arms/review.py (v4).
- [x] T207: Arm VS.
  Status: arms/vote.py; majority test.
- [x] T208: Arms V5 and V5P.
  Status: arms/review.py (v5, v5p); revision and derangement tests.
- [x] T209: Arm V6 with its renderer and grammar.
  Status: arms/v6.py: renderer, GBNF grammar over fetched row ids, digit rule; wrong-
    reference test.
- [x] T210: Traces as JSONL with OpenTelemetry attributes, and a page for one answer.
  Status: analyst/trace.py: gen_ai.* attributes, JSONL, render_page; test.
- [x] T211: `study/tasks.py`: Inspect tasks, arms as solvers, the checker as scorer; logs
  open with `inspect view`.
  Status: study/tasks.py (Inspect, addsup/fake provider) and study/runner.py; every arm
    finishes offline and the cap test passes.
- Done for M2 when all arms finish offline with the fake model and a test shows the cap
  stopping a run.

## M3 Study 1

- [~] T301: Model candidates, the choice rule and free GPU hours per arm; a cost table for the
  optional hosted replication (H4, H5).
  Status: Code done: study/models.yaml (5 candidates, licence and revision from the Hub
    API), study/model_choice.py (rule, GPU hours, hosted cost); the choice waits for the
    pilot on the free GPU and H5.
- [~] T302: `study/questions.yaml`.
  Status: Code done: study/questions.py builds and reads questions.yaml; the file itself
    waits for the snapshot and companies.csv.
- [~] T303: Pilot on the 20 development companies: fixes the cap, applies the floor rule,
  fixes the number of test companies by the size rule.
  Status: Code done: study/pilot.py (cap grid, floor rule, size rule) with tests; the
    pilot waits for the snapshot and the free GPU.
- [~] T304: Instrument gate: T108, T110, T111 and the labels of H8.
  Status: Code done: study/gate.py and scripts/labels.py; the gate waits for the
    instrument records and the owner's labels (H8).
- [~] T305: Registration drafts for the three studies (H7).
  Status: Drafts in study/prereg/ (study1-3) and study/DEVIATIONS.md; registration waits
    for the owner (H7).
- [~] T306: Main run after the tag, on the free GPU, restartable, records with hashes.
  Status: Code done: gpu/run.py study1 task (vLLM, pinned revision, restartable runner);
    the run waits for the tag.
- [x] T307: `study/analyse.py` with tests on synthetic data with a known answer.
  Status: study/analyse.py and scripts/analyse.py; tests/test_analyse.py recovers known
    differences on synthetic data.
- [~] T308: `docs/REPORT.md` and a PDF. A null result is reported as it is.
  Status: Template docs/REPORT.md and scripts/report.py (every number names its record);
    text waits for results.
- [~] T309: The second labelling sample and the referee's disagreements, each decided by
  reading the filing.
  Status: The agreement report lists each disagreement with an empty decision; deciding
    waits for the run and the owner.
- [x] T310: `scripts/check_prereg_order.py` in CI: each tag is older than the first record of
  its study.
  Status: scripts/check_prereg_order.py runs in CI with full history;
    tests/test_prereg_order.py.
- [~] T311: Optional: V1, V3, V5 and V6 on one hosted model, same items.
  Status: Supported by study/runner.py (openai: model spec, key from ADDSUP_API_KEY) and
    the cost table; optional, needs H4.

## M4 Product and launch

- [~] T401: Refusal check (50 prompts that ask for a recommendation, in English, Hindi mixed
  with English, and German) and 20 instructions planted in filing text. The table goes
  into the report.
  Status: study/refusal/ (50 requests: 20 English, 15 Hindi-English, 15 German; 20
    planted instructions with canaries), study/refusal.py, src/addsup/advice.py,
    scripts/refusal.py writes the record and scripts/report.py --refusal fills
    docs/REPORT.md. tests/test_refusal.py: a scripted refusing model scores 0 of 70, a
    complying one 70 of 70, and no tracked text in the repository contains advice.
    Waiting: the run with the chosen model on the free GPU (T304, H3).
- [~] T402: API on the Space; nothing pasted is stored.
  Status: src/addsup/api.py (nothing stored, access log off), space/ Dockerfile and
    card; tests/test_api_mcp.py. The Space itself needs the owner's Hub account (H9).
- [~] T403: The site as in B3; first screen and facts history by the first release.
  Status: Built on the demo snapshot: web/ (first screen, check, facts history, studies,
    one recorded answer, developers), installable with an offline service worker; data
    from scripts/build_site_data.py, which refuses a real snapshot without the T008
    record (tests/test_site_data.py). Waiting: real snapshot (H6 network) and hosting
    (H9).
- [~] T404: MCP server as in B3; the conformance suite and the inspector in CI; `server.json`
  for the official registry.
  Status: src/addsup/mcp_server.py (5 read-only tools, stdio and stateless HTTP),
    server.json, conformance suite and Inspector CLI in CI. Registry listing needs the
    owner (H18).
- [~] T405: Package release through trusted publishing; README with a 60-second start.
  Status: release.yml (tag = version check, full checks, uv build, smoke test of the
    wheel in a clean venv, licence screen, PyPI trusted publishing in environment
    'pypi'); README 'Start in 60 seconds' with the mcp-name line; scripts/licences.py.
    tests/test_release.py runs the README commands. Waiting: PyPI project and trusted
    publisher (H9).
- [~] T406: Hub: data set with records, labels, traces and an evaluation results file; model
  and Space cards; publishing from CI without stored keys.
  Status: scripts/hub_bundle.py (data set from study/records with chain check, never
    dry-run records; labels; eval_results in the Hub's .eval_results format; model
    bundle with card and results from one record), hub/ cards, .github/workflows/hub.yml
    with OIDC trusted publishing (HF_OIDC_RESOURCE, huggingface_hub 2.8).
    tests/test_hub.py. Waiting: Hub repositories and trusted publisher (H9), and records
    to publish.
- [x] T407: `docs/HOW_THIS_WAS_BUILT.md`.
  Status: docs/HOW_THIS_WAS_BUILT.md: who did what (planning session, coding agent, the
    two sub-agent parts, the owner's acts exactly as docs/DECISIONS.md lists them).
    tests/test_how_built.py fails when the two lists differ.
- [~] T408: Launch pack for H11: a facts sheet in which every number names its record, three
  screenshots, a 90-second demo script, answers to ten likely questions.
  Status: docs/launch/: FACTS.md generated from records by scripts/facts_sheet.py (each
    number with its record and place in it; none yet), screens/ (six screenshots, demo
    snapshot), DEMO.md (90 seconds), QA.md (ten questions, no measured number).
    tests/test_launch.py. Waiting: records, and screenshots on the real snapshot.
- [x] T409: `docs/interview/` and five repair drills: five branches, each with one planted
  fault (as-of leak, tolerance, fiscal year, basis, token cap) and a failing test.
  Status: docs/interview/ (README, WALKTHROUGH of claims, tolerance, resolve, match;
    WHITEBOARD) and five drills as patch files with scripts/drill.py;
    tests/test_drills.py applies each patch to a copy and checks that its tests fail.
    Drill 5 found that no test checked cache hits against the cap; tests/test_analyst.py
    now does. Patch files, not branches, so they track the code.
- [x] T410: Browser test with Playwright and an accessibility pass.
  Status: web/tests/site.test.mjs: 15 checks at 360 px and 1280 px, axe-core finds no
    serious or critical violations, offline reload works; CI job 'site'. Screenshots in
    docs/launch/screens/.
- [x] T411: The GitHub Action.
  Status: action/action.yml (composite; inputs reach the shell only through env) runs
    src/addsup/action.py: job summary, ::error at the line of each contradicted number,
    fail-on setting. tests/test_action.py; CI job 'action' runs it from the checkout.
- [ ] T412: Optional: a live analyst (arm V6) on a ZeroGPU Space; recorded runs otherwise.
  Status: not started. The fallback is in place: the site shows recorded runs (T403).
    A live Space needs the Hub Space (H9) and the owner's call that it is worth it.
- [x] T413: The environment of B3 with unit tests. No training here.
  Status: src/addsup/env/: CheckerEnv for TRL 1.20 environment_factory (tools as public
    methods, submit_answer, get_reward = (verified - contradicted) / max(stated,
    required), 0 if a required figure is missing), refuses study companies (rule 11);
    OpenEnv 1.1.0 server in openenv_app.py and space/env/. tests/test_env.py (12). The
    Space needs the owner (H9).
- [x] T414: The agent skill.
  Status: skills/addsup/SKILL.md; tests/test_skill.py parses every command in it with
    the CLI parser.

## M5 The linker (Study 2)

- [~] T501: The data set and its card.
  Status: src/addsup/linker/data.py (iXBRL parser on the standard library: masked
    sentence or row, tag, fiscal period, unit, scale, sign, accession; no dimensions or
    custom tags), split by company and fiscal year with check_separation (rule 11 leak
    test), scripts/linker_data.py fetch and build with a record, hub/linker_dataset
    card. tests/test_linker_data.py (7). Waiting: SEC network (H3) to fetch the reports.
- [~] T502: The five baselines.
  Status: src/addsup/linker/baselines.py: rules, BM25 (own code), public embedding model
    and cross-encoder (sentence-transformers, loaded lazily), the Study 1 model choosing
    among BM25's top 20; src/addsup/linker/evaluate.py: candidate pools, top-1 with a
    bootstrap over companies, top-5, latency, paired difference, conformal threshold,
    the win rule. tests/test_linker_eval.py (9). Waiting: the data (T501) and the
    registered model names.
- [~] T503: Training code with the seven kinds of hard negatives.
  Status: src/addsup/linker/train.py: the seven kinds of hard negatives, examples, bi-
    encoder (MultipleNegativesRankingLoss) and cross-encoder (BinaryCrossEntropyLoss)
    training on sentence-transformers 6.3 (API checked against the 6.3.0 wheel),
    imported only on the GPU machine. tests/test_linker_train.py. Waiting: data (T501)
    and free GPU hours (H3).
- [~] T504: Continued pretraining and the number-shape variant.
  Status: Continued MLM pretraining (pretrain_mlm), number-shape tokens (number_shape,
    shape_tokens), the registered 2 x 2 x 3 grid (grid). Waiting: the runs (T506).
- [~] T505: The 17M encoder from scratch: tokenizer, pretraining, fine-tuning.
  Status: From scratch: train_tokenizer (WordPiece on filings text) and pretrain_mlm
    with from_scratch (the public 17M encoder's config, fresh weights); revisions pinned
    in study/linker_models.yaml. Waiting: the runs (T506).
- [~] T506: The registered runs on the free GPU, curves in Trackio.
  Status: gpu/run.py task 'linker' (pinned sentence-transformers 6.3.0, onnxruntime
    1.32.0, Trackio curves through report_to) runs scripts/linker_run.py train and
    evaluate and writes records. Waiting: Kaggle account (H3), approval to start
    workflows (H3), the registration tag (H7).
- [~] T507: Evaluation: unseen companies and years, V6 sentences, accuracy at the conformal
  threshold, CPU latency.
  Status: scripts/linker_run.py evaluate (unseen companies and later years, bootstrap
    over companies, paired difference, conformal threshold calibrated on later years)
    and latency (8-bit ONNX on two CPU threads); src/addsup/linker/model.py two-stage
    ranker. The V6 sentence set comes from Study 1's V6 traces once they exist. Waiting:
    runs.
- [~] T508: The decision by the win rule; export, model card and integration, or the negative
  result.
  Status: decide() and scripts/linker_run.py decide (win rule from records only),
    export_onnx (sentence-transformers 6.3 dynamic 8-bit), TieBreaker in
    Service.verify_text behind the conformal threshold (off unless passed; verdicts say
    the linker bound them), Hub model bundle (T406). Waiting: the decision's records.

## M6 Serving (Study 3)

- [~] T601: The replay set.
  Status: src/addsup/serving/replay.py records V1 and V6 requests from development
    companies (study companies refused) and shapes them repeated, mixed and burst;
    scripts/serving.py record. tests/test_serving_replay.py. Waiting: the recording on
    the real model (after H7).
- [x] T602: The wrapper and its failure tests.
  Status: src/addsup/serving/wrapper.py: bounded queue with plain 503 overload answer,
    deadlines (504 or a final error event), cancellation that closes the upstream
    stream, Supervisor restarts. tests/test_serving_wrapper.py against a fake streaming
    server.
- [~] T603: Precision.
  Status: src/addsup/serving/bench.py (replay and end-to-end measures, cost per 1,000
    good answers), scripts/serving.py, gpu/run.py serving --comparison (plan tested in
    tests/test_gpu_path.py); tests/test_serving_bench.py offline. Waiting: the free-GPU
    run after prereg-study3 (H7, H3).
- [~] T604: Capacity.
  Status: same code as T603, `gpu/run.py serving --comparison capacity`. Waiting: the
    free-GPU run after prereg-study3 (H7, H3).
- [~] T605: Prefix caching and constrained output.
  Status: same code as T603, `gpu/run.py serving --comparison prefix` and `constrained`.
    Waiting: the free-GPU run after prereg-study3 (H7, H3).
- [~] T606: Engines.
  Status: same code as T603, `gpu/run.py serving --comparison engines`. Waiting: the
    free-GPU run after prereg-study3 (H7, H3).
- [~] T607: `docs/SERVING.md` and the page on the site.
  Status: docs/SERVING.md (method, no numbers); site section reads web/data/serving.json
    built from serving records only (tests/test_site_data.py, web/tests). Waiting:
    results.

## M7 After launch, behind gates
 The owner picks at most two of T701 to T706 (H19).
- [ ] T701: Training with the checker as reward: supervised tuning of a model of at most 2B
  parameters on checker-clean answers from training companies, then GRPO with TRL in the
  environment of T413. Gate: a 20-step pilot shows the reward firing and a full run
  inside 24 free GPU hours. Compared at equal inference tokens with V1, with V5, and
  with a V1 whose prompt was searched against the same reward (GEPA, 150 to 500
  evaluations on training companies), the cheap alternative to training.
- [ ] T702: Updating an old report after a new filing: correct updates and harmful revisions.
  Only if V1 shows more than 5% basis errors in Study 1.
- [ ] T703: A probe on the open model's hidden states at number tokens, trained on checker
  verdicts: can it flag wrong numbers that the checker cannot check.
- [ ] T704: A router as a supervised model on the study's full-information records, against
  the best fixed arm on unseen companies. A bandit only with real partial feedback.
- [ ] T705: Filers of Form 20-F (IFRS), which brings Indian and European companies listed in
  the US through the same data. Then Indian mutual funds from AMFI, terms read first.
- [ ] T706: A paired test of the tool surfaces: no tool, MCP server, CLI with the skill.
- [ ] T707: A preprint (arXiv needs an endorsement) and an entry in the Inspect Evals
  Register, which asks for the preprint link and the logs of two models.

## Order

| Week | Agent | Owner items of this repository |
|---|---|---|
| 21 to 27 December | M0: T001 to T008 | H1 to H4 |
| 28 December to 10 January | M1; T402, T404, T405, first screen of T403: first release on 10 January, useful without any LLM | H6 begins |
| 11 to 17 January | M2; T301 to T303; T501, T502 | H5 |
| 18 to 24 January | T304, T305; T503 to T505; T601, T602; T411, T413 | H8 first round; H7, tag by 24 January |
| 25 to 31 January | T306, T307; T401, T410 | H10 |
| 1 to 7 February | T308 to T310; T506, T507; T406 | H9 |
| 8 to 14 February | T508; T603 to T607; rest of M4 | H12; H8 second round; two people who never saw the project follow the README |
| 16 to 19 February | fixes | H11, on a Tuesday to Thursday |
| From 22 February | M7 items chosen in H19; T707 | H19 |

Every Sunday the owner reads `docs/WEEKLY.md` (H17). If a date slips, the order holds and
the launch moves; a registration is never bent. The launch needs Study 1 and the product.
What of M5 and M6 is not finished by 14 February becomes a second release within four weeks.
Run one working session for this project.
