# Study 2: a linker from a number in text to the filed fact it states

Status: DRAFT by the coding agent (T305), not registered. The owner reads, edits and tags
(`prereg-study2`, H7).

## Task
Given a sentence or a table row with one number masked, and the fact keys of that company
visible at the as-of time, rank the key (tag, period, unit) that the number states.

## Data (T501)
Sentences and table rows with inline XBRL tags from reports of filers outside the 150
study companies (rule 11; a CI test fails on a leak). Fields: text, span, tag, period,
unit, scale, sign, accession number. Standard tags without dimensions. Train on fiscal
years up to 2024; test on 2025 and 2026 and on companies never seen. Second test set: the
sentences of arm V6 of Study 1, where every number comes from a known fact row.

## Baselines (T502)
The checker's rules (`addsup.linker.rules`), BM25, a public embedding model, a public
cross-encoder, and the Study 1 model choosing among 20 candidates.

## Model (T503 to T505)
Bi-encoder (50 candidates) then cross-encoder, both from the public Ettin encoder (MIT).
Hard negatives of seven kinds. Registered comparisons: continued masked-language
pretraining on filings text, yes or no; number-shape tokens, yes or no (two by two, three
seeds); the public 17M encoder against a 17M encoder of the same shape pretrained from
scratch on filings text.

## Primary outcome
Top-1 accuracy on unseen companies, with a 95% interval by a bootstrap over companies.

## Win rule (T508)
The best trained model beats the best baseline in top-1 accuracy on unseen companies by
at least 5 points, interval above zero, and answers one item within 150 milliseconds at
the 95th percentile on two CPU cores as ONNX with 8-bit weights. Won: it becomes the
tie-breaker for free text in `verify_text` behind a conformal threshold. Lost: the rules
stay and the result is published as it is.
