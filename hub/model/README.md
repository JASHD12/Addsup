---
license: mit
library_name: sentence-transformers
pipeline_tag: text-ranking
tags:
- finance
- sec
- xbrl
- addsup
---

# AddsUp linker

Links a number in a sentence to the filed XBRL fact it refers to (Study 2 of AddsUp).
Built from `{base_model}` at revision `{base_revision}`; trained on filers that are not
among the study companies (the split is by company and by fiscal period; a CI test fails
on a leak).

Results, each from a record in the AddsUp repository (`{record}`):

{results}

Use with the `addsup link` command or the `addsup` package. It ranks candidate facts; the
checker, which has no trained part, decides the verdict. It gives no investment advice.
