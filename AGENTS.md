# AGENTS.md

Rules for any coding agent that works in this repository. They come from the planning
pack of 21 December 2026 (revision 2, section "Rules", B2). The owner's word in a working
session is the instruction; these rules hold unless the owner changes them here, with the
change logged in `docs/DECISIONS.md`.

What the project is: `README.md`. How it is built: `docs/DESIGN.md`. What to do next:
`TASKS.md`. What waits for the owner: `HUMAN_TODO.md`.

## Rules

1. Work from `TASKS.md` (T ids) and `HUMAN_TODO.md` (H ids). The ids below are the starting
   list; the repository's files win once they exist. One task per pull request, tests with
   every change.
2. No recommendation, ever: no buy, sell, hold, price target, "undervalued" or allocation
   advice in code, prompts, site or README. T401 tests this.
3. Official data only. Every fact carries its tag, period, form, accession number, filing
   date and acceptance time. As-of rule: nothing accepted after the as-of time is visible
   to any code path.
4. No number without a recorded run. Every number in README, site and report comes from a
   file under `study/records/` and names it.
5. Register before measuring. One file per study under `study/prereg/`, tagged before that
   study's main run. Prompts and thresholds are tuned on development data only. Every
   deviation goes into `study/DEVIATIONS.md` with date and reason.
6. Who did what. The agent writes the code. `docs/DECISIONS.md` and
   `docs/HOW_THIS_WAS_BUILT.md` record what the owner decided, reviewed, labelled and
   wrote. Public text follows that record and never says more. If the owner takes H15,
   the agent writes the tests for `verify/tolerance.py` and never its body.
7. Money. The budget is zero. GPU runs use free hours only, through the workflows of T007.
   Nothing paid without an approved line in `HUMAN_TODO.md` (amount, purpose, date). Tests
   use a fake model.
8. The agent never posts, creates accounts, changes repository settings or secrets,
   spends, force-pushes, rewrites history or starts other autonomous agents. It may start
   this repository's own workflows once the owner has written that approval into the
   repository (H3).
9. No personal data in the repository. The SEC contact string comes from the environment
   variable `SEC_USER_AGENT`. Text that users paste on the site is not stored or logged.
10. Third-party code and data. `sec-edgar-mcp` is AGPL-3.0: do not copy from it or depend
    on it. Usable with attribution: `edgar-pit` and `edgartools` (MIT), the code of
    Filing-Evidence (Apache-2.0) and its data (CC BY 4.0), `crossfoot` and `numaudit`
    (MIT), Ettin encoders (MIT). Not copied into ours: FNXL (non-commercial) and
    FinanceBench (no licence file in its repository). `THIRD_PARTY.md` lists everything.
11. Separation. The 150 study companies never appear in any training data. Splits are by
    company and by fiscal period, and a test in CI fails on a leak. The checker that
    scores a study contains no trained part.
12. Scope is closed until launch. New ideas go to `docs/IDEAS.md`, not into the task list.
13. Plain wording in every public text: what was measured, on which companies, with which
    model, on which GPU, on which date.
14. Stop and ask when: T001 finds a study done in the same form; a data source's terms
    forbid the use; no free GPU path works; a run would need money; the checker fails its
    gate (T304).

## Working notes for agents

- Run the checks before every commit: `uv run ruff check .`, `uv run ruff format --check .`,
  `uv run mypy`, `uv run pytest`. All pass offline; tests never touch the network.
- Development branch work goes on the branch the session names. No pull request unless
  the owner asks for one. One task per commit series, and the commit message names the
  task id.
- When a task is done, mark it in `TASKS.md` and say in one line what proves it.
- When something needs the owner, add or update a line in `HUMAN_TODO.md` and stop that
  thread of work; do not work around it.
- Never commit the owner's private planning files (the handover plan). Only the pack's
  project parts belong in this repository.
