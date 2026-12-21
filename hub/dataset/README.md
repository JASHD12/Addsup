---
license: mit
pretty_name: AddsUp study records
language:
- en
tags:
- finance
- sec
- xbrl
- llm-evaluation
- fact-checking
configs:
- config_name: records
  data_files: "records/**/*.json"
---

# AddsUp study records

The recorded runs behind every number AddsUp publishes: the checker's verdicts on LLM
answers about US listed companies, the owner's labels, and the traces of each answer
(OpenTelemetry `gen_ai.*` spans). Built by `scripts/hub_bundle.py` from the repository's
`study/records/` at commit `{commit}`.

- Records: one JSON file per run, hash-chained in `records/CHAIN.jsonl`; each names its
  inputs (snapshot, model and revision, prompts, settings).
- Labels: the owner's labels of sampled claims (`labels/`), the only human check of the
  instrument.
- Traces: `records/traces/*.jsonl`, one line per span.
- `eval_results/`: the study's outcomes in the Hub's evaluation results format, each
  naming the record it comes from.

What was measured, on which companies, with which model, on which GPU and on which date is
in each record and in the report (`docs/REPORT.md` in the repository). The facts come from
the SEC's XBRL data; the records hold no personal data and no pasted user text.

AddsUp measures whether numbers match the filings. It gives no investment advice.

Contents of this upload:

{contents}
