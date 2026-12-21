# THIRD_PARTY.md

Everything from outside this repository that it uses, copies or depends on (rule 10).
A line is added in the same commit that brings the code, data or dependency in. Licences
are checked again in T003 and recorded with a quote and date in `docs/DATA.md`.

## Copied or adapted code

None yet. Files adapted from another project name their origin in the file header and
get a line here (project, path, commit, licence).

## Data

| Source | What | Terms | Status |
|---|---|---|---|
| SEC EDGAR XBRL "company facts" and "submissions" | Facts and filing metadata | US government data; SEC fair-access policy (T003 quotes it) | Planned (T004) |

## Allowed with attribution (from the plan; licence to confirm in T003)

| Project | Licence | Planned use |
|---|---|---|
| `edgar-pit` | MIT | Outside check of the fact layer (T111); same restatement definitions |
| `edgartools` | MIT | Fixtures and comparison |
| Filing-Evidence code | Apache-2.0 | Outside answer set (T111) |
| Filing-Evidence data | CC BY 4.0 | Outside answer set (T111) |
| `crossfoot` | MIT | Seeded-error comparison (T108) |
| `numaudit` | MIT | Seeded-error comparison (T108) |
| Ettin encoders | MIT | Base of the linker (M5) |
| forecast-arena, datapilot (owner's own) | MIT | Reuse listed in the plan, B4 |
| `openenv` 1.1.0 | BSD-3-Clause | Optional extra `env`: OpenEnv server of the checker environment (T413); no code copied |
| TRL `environment_factory` contract | Apache-2.0 | Interface only, read from trl 1.20.0; TRL is not a dependency |

## Not used

| Project | Why |
|---|---|
| `sec-edgar-mcp` | AGPL-3.0: no copying, no dependency |
| FNXL | Non-commercial licence: not copied into this repository |
| FinanceBench | No licence file in its repository: not copied into this repository |

## Python dependencies

Declared in `pyproject.toml`, resolved in `uv.lock`. Their licences are listed by T003
before the first release.
