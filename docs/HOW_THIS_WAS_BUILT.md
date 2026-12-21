# How this was built

Rule 6: this page says who did what, and never more than `docs/DECISIONS.md` records. When
that record grows, this page follows it (a test checks that every decision listed there is
listed here).

## Who did what

**The plan.** A planning session produced the planning pack (revision 2): the product, the
three studies, the rules, the task list and the owner's list. The owner approved it as the
starting plan.

**The code.** A coding agent (Claude Code) wrote the code, the tests, the workflows and the
documents in this repository, in one working session that started on 21 December 2026,
under the rules in `AGENTS.md`. Each commit names its task.

Two parts were written by sub-agents of that session, each given a narrow brief:

- The referee (`referee/`, T110), an independent second checker for the agreement study.
  Its brief was to read `docs/DESIGN.md` only. It reports that it opened no file under
  `src/` or `tests/`, but one `git status` showed it some file names there. This is stated
  in `referee/README.md` ("Provenance") and waits for the owner's decision in
  `HUMAN_TODO.md`.
- The related-work reading (T001), summarised in `docs/RELATED_WORK.md`, with the papers
  it could not reach listed there.

**The owner.** What the owner has done is exactly what `docs/DECISIONS.md` lists:

| Date | Decision |
|---|---|
| 2026-12-20 | GPU work uses free hours only; the budget is zero |
| 2026-12-20 | The coding agent writes the code; the owner sets questions, reviews, labels and signs decisions |
| 2026-12-21 | Plan revision 2 approved as the starting plan |
| 2026-12-21 | Work starts ("start implementing this plan") |
| 2026-12-21 | Keep building everything that can be built offline; dependencies on the owner, network or accounts are handled later |
| 2026-12-21 | The agent may push to the existing repository `jashd12/addsup` |

As of this page's last update the owner has not yet reviewed the code, labelled claims,
tagged a registration or run a study; those are owner items in `HUMAN_TODO.md` (H6 to
H10), and this page will say so when the record does.

## What was not done by anyone yet

No study has run. No number in the README, the site or the report comes from a real run;
the site shows invented demo companies and says so. Every number published later names
its record under `study/records/` (rule 4).

## How the work is checked

- Tests run offline with a fake model; CI runs lint, types, tests, the MCP conformance
  suite, the browser and accessibility test, and the Action.
- The checker is measured against seeded errors, the referee, outside answer sets and the
  owner's labels (`docs/REPORT.md`, "Instrument checks").
- Registrations are tagged before their main runs, and CI checks the order (T310).
