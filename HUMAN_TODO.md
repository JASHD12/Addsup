# HUMAN_TODO.md

What waits for the owner (H ids). Starting list from the planning pack of 21 December 2026,
revision 2; this file wins from now on. The agent adds lines here and never does these
items itself. "You" means the owner.

## Waiting now

Items the agent is blocked on today, newest first. The owner moves an item to "Done" with
the date.

- T001, before tagging Study 1 (H7):
  - Read arXiv 2611.04375, "LLM-Generated Investment Research Memos Need Validation". It
    checks agent-written memos against filings, which is Study 1's outcome
    (`docs/RELATED_WORK.md`, finding 8). Decide whether Study 1 stays as drafted, with
    that paper cited as the nearest work.
  - Open SSRN 7415198 in a browser; SSRN refuses the agent. Note whether it counts
    verdicts that flip between first-filed and restated values (gap c).
- Study 3 inputs (T603 to T606), before its main run: (a) the 4-bit AWQ checkpoint and
  the GGUF repository (16, 8, 5 and 4-bit files) of the Study 1 model, each at a pinned
  revision, or a decision that the agent picks and pins them; (b) the public hourly price
  of a T4 and its source, for cost per 1,000 good answers (`--hourly-price`,
  `--price-source`); (c) the Kaggle data source holding `replay.jsonl` and the snapshot.
  llama.cpp is pinned to release tag `b13559`, the latest on 21 December 2026.
- H9 and H3, PyPI (T405): create the PyPI project `addsup`, add a trusted publisher for
  `jashd12/addsup`, workflow `release.yml`, environment `pypi`, and create that
  environment in the repository settings. Then a release is: set the version in
  `pyproject.toml` and `src/addsup/__init__.py`, push the tag `vX.Y.Z`. The agent never
  pushes a release tag.
- H18, MCP registry (T404): before publishing `server.json`, check its `$schema` URL and
  fields against the registry's current documentation (the agent could not reach it), and
  publish with your own GitHub login (`mcp-publisher login github`).
- H9, Hub (T402, T406, T413): Space for the API and site (`space/`), Space for the
  environment (`space/env/`), and the data set `jashd12/addsup-records` and the model
  repository. For keyless publishing (T406), add `jashd12/addsup`, workflow `hub.yml`, as
  the data set's trusted publisher on the Hub, and create the repository environment
  `hub`. Nothing is pushed to the Hub by the agent.
- Reuse of forecast-arena and datapilot (plan B4): this session's GitHub access covers
  only `jashd12/addsup`, so the agent could not read them. Add them to the session if the
  reuse should happen; otherwise the parts were written fresh.

- T110 provenance: the referee was written by a sub-agent of the coding session, not in a
  separate session. It was told to read `docs/DESIGN.md` only and never `src/` or
  `tests/`; it reports that it opened neither, but one `git status` showed it some file
  names under them (`referee/README.md`, "Provenance"). Decide: keep it as it is, with that
  sentence in the report, or have it rewritten in a fresh session that has only
  `docs/DESIGN.md`.
- H1: the public repository exists as `jashd12/addsup`? The agent works in this
  repository; confirm it is the one meant, and that it is public or will be at launch.
- H2: set `SEC_USER_AGENT` (a project contact alias, for example
  `AddsUp research addsup@your-alias.example`) as an environment variable of the agent's
  session and, later, as a repository secret for the snapshot workflow. T004 refuses to
  run without it.
- H3, network part: approved on 21 December 2026 in the session's prompt. A personal
  cloud environment `addsup` now allows `www.sec.gov`, `data.sec.gov`, `arxiv.org`,
  `export.arxiv.org`, `aclanthology.org`, `papers.ssrn.com`, `www.kaggle.com` and
  `huggingface.co`. arXiv, the ACL Anthology and Kaggle answer. The SEC answers 403 to any
  request without a declared contact, so the real snapshot (T004, T005, T008, T102, T111)
  still waits on H2.
- T003: Kaggle's terms page renders only in a browser (its HTML holds no text), so the
  agent cannot quote it: read it and paste the sentence on notebooks and GPU use into
  `docs/DATA.md`, or say where a plain copy lives. The SEC's terms page needs H2 first;
  then the agent adds that quote.
- T006: check the name "AddsUp" in the trademark registers (USPTO, EUIPO, India) before
  the first release; the package registries are free (`docs/NAME_CHECK.md`).
- T001 finding to decide on: the linker data set is not wholly new (HiFi-KPI links numbers
  to label, period and unit). Study 2 is kept with a narrower claim (`docs/RELATED_WORK.md`,
  finding 3); say if you want it dropped instead.
- H3, Kaggle part: a Kaggle account with phone check, its API token stored as repository
  secrets `KAGGLE_USERNAME` and `KAGGLE_KEY`. T007 needs it.
- H3, workflow approval: to let the agent start this repository's own workflows, write
  the approval into the section "Approvals" below (date, which workflows, any limit).
- H4: spending. Zero unless you write a line under "Approvals".

## Approvals

Written by the owner only. The agent reads this section and never edits it.

| Date | What is approved | Limit | Signed |
|---|---|---|---|

## All items

| Id | Minutes | Item |
|---|---|---|
| H1 | 15 | Create the public repository `addsup` with the MIT licence |
| H2 | 20 | A project contact address for the SEC User-Agent (an alias), set as `SEC_USER_AGENT` |
| H3 | 60 | What an agent may not create: a Kaggle account with phone check and an API token stored as a repository secret; a trusted publisher on the Hub and on PyPI; network for the agent's session; a file in the repository that approves starting its own workflows |
| H4 | 10 | Spending: zero by default. Optional: up to 60 euros for T311 |
| H5 | 20 | Approve the model choice after T301 |
| H6 | 300 | Understand the core: read the four verify files with the agent's walk-through, do the five repair drills, write down the three hardest cases in your own words |
| H7 | 90 | Registration: read the drafts, change what you disagree with, tag, and create the release on the GitHub web page so that the date is the server's |
| H8 | 240 | Label 100 claims before the main run and 60 after it. The only human check of the instrument |
| H9 | 45 | PyPI project; Space, data set and model repositories on the Hub |
| H10 | 120 | Read 20 contradicted claims and write the failure analysis in your own words |
| H11 | 240 + 360 | Write the launch post yourself, post it, answer every comment for six hours |
| H12 | 360 | Interview material in your own words; say the pitch aloud to one person |
| H13 | optional | Endorsement for arXiv, or a DOI at Zenodo (T707) |
| H14 | optional | App stores, only under the trigger in B8 |
| H15 | optional, 180 | Write `verify/tolerance.py` by hand, about 60 lines, against its tests |
| H16 | optional, 15 | One run on a newer GPU inside the credits of your Hub plan |
| H17 | 30 a week | Sunday: read `docs/WEEKLY.md`, approve or reject what waits |
| H18 | optional, 60 | Registry and directory forms that need your account |
| H19 | 30 | Pick at most two of T701 to T706 |

Without the optional items this is about 35 hours. About 4 of them cannot be done by an
agent at all (H1 to H3, H7, H9). H6, H10 and H12 are what an interviewer will test.
If H8 is skipped, the report says "no human labels" and rests on the referee.

## Done

| Id | Date | Note |
|---|---|---|
