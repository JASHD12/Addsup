---
license: mit
pretty_name: AddsUp linker data (masked numbers to XBRL fact keys)
language:
- en
task_categories:
- text-classification
tags:
- finance
- xbrl
- sec
- entity-linking
configs:
- config_name: default
  data_files:
  - split: train
    path: train.jsonl
  - split: test_years
    path: test_years.jsonl
  - split: test_companies
    path: test_companies.jsonl
---

# AddsUp linker data

Sentences and table rows from US companies' 10-K and 10-Q reports, each with one reported
number replaced by `[NUM]`, and the fact the number states: its XBRL tag, fiscal period,
unit, scale and sign, with the filing's accession number. Built by
`scripts/linker_data.py` from the companies' inline XBRL, where every reported number is
tagged by the company itself (T501, Study 2 of AddsUp).

- Standard `us-gaap` tags without dimensions (version 1).
- Splits by company and by fiscal year: `train` holds fiscal years up to 2024;
  `test_years` holds later years of the same companies; `test_companies` holds companies
  never seen in training. A text seen in training is never a test item.
- The 150 companies of AddsUp's Study 1 are not in any split; a CI test fails on a leak.

Fields: `id`, `cik`, `accn`, `fy`, `form`, `text`, `span_start`, `tag`, `period`, `unit`,
`scale`, `sign`, `value`, `kind` (`sentence` or `row`).

The counts of items and companies are in the build record named in the upload
(`linker-data` kind); this card states none of its own. The source is the SEC's EDGAR
archive. No personal data.
