# Related work (T001)

Read on 21 December 2026 by the agent, before the checker's code (rule order of the plan:
the skeleton and this check first). Notes per item, with exact quotes and what was actually
read, are in `docs/related_work/papers_notes.md` and `docs/related_work/repos_notes.md`.

## What could be read

arXiv, the ACL Anthology web site, SSRN and sec.gov were not reachable from the agent's
session (`HUMAN_TODO.md`, H3). So:

- **Abstracts only** (Hugging Face paper API): VeriFin 2608.10213, AUDITFLOW 2606.03031,
  The Cost of Consensus 2605.00914, AlphaAgents 2508.11152, Rethinking Verification in Agent
  Harnesses 2610.34577, SymGen 2311.09188, FinTagging 2505.20650, error bars 2411.00640, and
  works found by search: 2612.04570, 2508.17536, 2611.32606, HiFi-KPI 2502.15411 and others.
- **More than the abstract**: Show Your Work 2611.24990 (paper source and protocol in the
  Filing-Evidence repository); NumTrace 2610.34887 (README, rules, results); the Hugging Face
  blog post of 11 December 2026 (in full); EMNLP 2026 "MoCA-Agent", "Verify, Then Argue",
  and the two quantisation studies (titles and abstracts from the ACL Anthology's data on
  GitHub); the code of `edgar-pit`, `edgartools`, Filing-Evidence, `crossfoot`, `numaudit`,
  NumTrace, FinTagging, FiNER-139, Ettin, `sec-edgar-mcp`.
- **Not read at all** (not on Hugging Face, not found by title): FinVerify 2611.20423,
  FinVeriQA 2611.25071, 2607.28576, **2612.13402** ("What Do Extra LLM Calls Buy?"),
  2612.19424, 2608.19626, 2607.11414, BudgetVerify 2609.33052, 2610.04642, SSRN 7415198.

The plan asked for 2612.13402, NumTrace, the two EMNLP papers, the SSRN paper, the placebo
papers, the probe paper and the two quantisation studies to be read in full. Of these only
NumTrace's repository and the ACL abstracts could be read. The conclusion below is therefore
provisional, and T001 stays open in `TASKS.md` until arXiv and SSRN can be opened.

## Findings that change the plan

1. **`crossfoot` and `numaudit` do not check against XBRL.** `crossfoot` checks text
   against records the caller passes in (with scale words, rounding and two-value
   derivations); `numaudit` only checks that a number occurs in data files. In T108 both are
   given the fixture facts as their sources; the comparison measures what a generic number
   checker misses (period, basis, restated values), not a rival XBRL checker.
2. **`edgar-pit`'s definitions are adopted exactly** (code read): every version is compared
   with the *first* version; a restatement is a change above 0.5% of the first value; a
   split adjustment applies to per-share values and share counts when the ratio is within
   0.5% of 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30, 40, 50 or 100; acceptance times come from
   the filing header in New York time, and without a header the later of the end of the
   filing day and the submissions time plus six hours. `src/addsup/facts/versions.py` and
   `facts/model.py` follow this; T111 compares the two.
3. **The number-linking data set is not wholly new.** HiFi-KPI (2502.15411, CC BY 4.0)
   links about 5 million numbers in filing paragraphs to an iXBRL label, period dates and
   unit, with no explicit scale field. FiNER-139 links tokens to concepts only; FinTagging
   to concepts only. What Study 2 can still claim: links with scale given explicitly,
   ranking the filed fact with the number masked, and a second test set of sentences written
   by an LLM. The data card (T501) cites HiFi-KPI and FiNER as the nearest sets, and no
   public text says "no public set exists".
4. **Debate and vote are replications.** 2508.17536 ("Majority Voting alone accounts for
   most of the performance gains typically attributed to MAD"), 2612.04570 (debate beats
   equal-call sampling only in one setting, by 3.1 points), and the Hugging Face post of 11
   December ("debate, a shared blackboard and a coordinator agent all scored at or below the
   token-matched vote") already answer the general question on question-answering tasks.
   Our V3-V1 and VS-V1 contrasts are replications on a new task (written analyses with many
   numbers, a token cap, a deterministic checker as the outcome), and the report says so.
5. **The placebo arm has a precedent.** "Verify, Then Argue" (EMNLP 2026 industry) reports
   that "reassigning labels to the wrong claims lowers the decision to the same extent", in
   investment decisions, not numeric accuracy. V5P stays; the report cites it.
6. **The checker-and-revise arm has a close precedent.** VeriFin grounds claims in XBRL and
   repairs answers ("up to 69.9% recovery") on question answering; Show Your Work found that
   check-and-retry "raises accuracy by up to 3.9 points" but never reduces wrong answers that
   pass the checks. V5 against V4 on written analyses remains open in this form.
7. **The most common failure is known.** NumTrace: wrong-account errors are "67.5-81.8%" of
   failing claims; Show Your Work: "57% … scale or unit errors and 30% take another period
   or column". The reason code `value_of_other_fact` and Study 1's count of it follow these.

## The four gaps

| Gap | Verdict | Evidence |
|---|---|---|
| One measure across design, training and serving, on written analyses with many numbers | Not found | Design studies score QA, multiple choice or code; none varies training or serving. Unread: 2612.13402 |
| Wrong numbers under quantisation (exact copying of filed numbers) | Not found | Quantisation studies measure task accuracy (8-bit "~0.8% drop", 4-bit "up to 59%"), agreement, safety; Show Your Work names quantisation only as a limitation |
| How often a verdict flips between first-filed and restated values | Not found, partly anticipated | NumTrace keeps the first-filed value and has one restated question but drops split-affected quarters and reports no flip count; `edgar-pit` versions values but evaluates no LLM. Unread: SSRN 7415198 |
| Public set linking a number in a sentence to concept, period, unit and scale | Partly covered | HiFi-KPI (no scale field), FiNER-139, FinTagging (concept only) |

Wording for public text, until the unread papers are read: "we found no work that applies
one deterministic measure to design, training and serving choices on written analyses with
many numbers".

## Conclusion

No study done in the same form was found; the debate and vote contrasts are answered on
other tasks and are run as replications with new factors (finding 4); the data set of Study
2 narrows its claim (finding 3). This is provisional until 2612.13402, SSRN 7415198 and the
other unread papers are read (`HUMAN_TODO.md`, network for arXiv and SSRN).

open
