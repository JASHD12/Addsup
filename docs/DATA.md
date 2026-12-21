# Data sources and their terms (T003)

For each source: what the terms allow, a quoted sentence, a link and the date read. Quotes
are exact. Where the agent's session could not open a page, the row says so and the owner
item in `HUMAN_TODO.md` holds the check. Not legal advice.

## SEC EDGAR

| What | Where | Status |
|---|---|---|
| XBRL company facts and submissions files | `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json`, `https://data.sec.gov/submissions/CIK##########.json` | Used by T004 |
| Filing headers (acceptance time) | `https://www.sec.gov/Archives/edgar/data/<cik>/<accession>.txt` (header part) | Optional in T004 |
| Ticker list | `https://www.sec.gov/files/company_tickers.json` | Used by T004 |
| Financial statement data sets (quarterly) | `https://www.sec.gov/dera/data/financial-statement-data-sets` | Used by the referee (T110) |

Terms: **not read yet.** `www.sec.gov` and `data.sec.gov` cannot be reached from the agent's
session (21 December 2026). What the plan relies on, to be confirmed with quotes from the
SEC's pages "Accessing EDGAR Data", "Privacy and security policy" and the developer FAQ:

- EDGAR data are public information from a US government source.
- Automated access must declare a User-Agent with a contact and stay at or below 10
  requests a second; `scripts/snapshot.py` declares `SEC_USER_AGENT` and stays at 5.

Until the quotes are added here, nothing built from SEC data is published (rule 14: a
source whose terms forbid the use stops the work).

## Hugging Face Hub

Terms of service, `https://huggingface.co/terms-of-service`, read 21 December 2026:

> "You own the Content you create!"

> "You hereby grant us a worldwide, royalty-free and non-exclusive license to use, display,
> publish, reproduce, distribute, and make derivative works of such Content to provide
> Services and as otherwise permitted under these Terms and our Privacy Policy"

Use: data sets, model, Spaces (T406, T402, T413). Each published data set carries its own
licence; data derived from SEC filings are published with the SEC's terms quoted on the card.

## Kaggle

Terms: **not read.** `kaggle.com` cannot be reached from the agent's session. Use: free GPU
runs started from a workflow (T007). The owner reads the terms with the account setup (H3)
and adds the quote here; the open questions are automated kernel pushes from CI and the
weekly GPU quota.

## Reused projects

Read 21 December 2026 from each project's repository (details and line references in
`docs/related_work/repos_notes.md`).

| Project | Link | Quote | Use here |
|---|---|---|---|
| `edgar-pit` | https://github.com/broiisapro/edgar-pit | `LICENSE`: "MIT License" | Same definitions (cited); outside check T111 |
| `edgartools` | https://github.com/dgunning/edgartools | `LICENSE.txt`: "MIT License" | Fixtures and comparison |
| Filing-Evidence code | https://github.com/pramana-research/filing-evidence | `LICENSE`: "Apache License / Version 2.0, January 2004" | Outside answer set T111; keep LICENSE and NOTICE if code is copied |
| Filing-Evidence data | same, `LICENSE-DATA.txt` | "... licensed under Creative Commons Attribution 4.0 International." Model outputs "remain subject to the licence of the model that produced them." | Answer key only; model replies not redistributed |
| `crossfoot` | https://github.com/ramvikrams/crossfoot | `LICENSE`: "MIT License" | Seeded-error comparison T108 |
| `numaudit` | https://github.com/tsurutanmen/numaudit | `LICENSE`: "MIT License" | Seeded-error comparison T108 |
| NumTrace | https://github.com/Layton2617/numtrace | Code "MIT License"; data "Creative Commons Attribution 4.0"; "Please do not train on it" | Cited; never in training data |
| Ettin | https://github.com/jhu-clsp/ettin-encoder-vs-decoder | Hub cards `license: mit` | Base encoders of the linker (M5) |
| HiFi-KPI | arXiv 2502.15411, Hub data set | Card: CC BY 4.0 | Cited as the nearest data set (T501) |
| FiNER-139 | https://github.com/nlpaueb/finer | Hub card `cc-by-sa-4.0` | Cited only (share-alike) |
| FinTagging | https://github.com/The-FinAI/FinTagging | Repo MIT; Hub copies `cc-by-4.0` | Cited only |
| `sec-edgar-mcp` | https://github.com/stefanoamorelli/sec-edgar-mcp | "GNU AFFERO GENERAL PUBLIC LICENSE / Version 3" | Not used, not copied (rule 10) |
| FinanceBench | https://github.com/patronus-ai/financebench | No licence file; Hub card `cc-by-nc-4.0` | Not copied |
| FNXL | https://github.com/soummyaah/FNXL | `CC BY-NC-SA 4.0` | Not copied |
| forecast-arena, datapilot | owner's repositories | MIT (per the plan) | Reuse per the plan, B4; each copied file names its origin |

## Python dependencies

Declared in `pyproject.toml`; all are under permissive licences (MIT, BSD, Apache-2.0) as
far as their PyPI records state. `scripts/licences.py` lists them from the installed
environment before each release (T405).
