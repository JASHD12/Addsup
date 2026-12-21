# Related work (T001)

Read on 21 December 2026 by the agent, before the checker's code (rule order of the plan:
the skeleton and this check first). Notes per item, with exact quotes and what was actually
read, are in `docs/related_work/papers_notes.md` and `docs/related_work/repos_notes.md`.

## What could be read

First pass (21 December 2026): arXiv, the ACL Anthology, SSRN and sec.gov were not
reachable from the agent's session, so most items were read from their abstracts on the
Hugging Face paper API:

- **Abstracts only**: VeriFin 2608.10213, AUDITFLOW 2606.03031, The Cost of Consensus
  2605.00914, AlphaAgents 2508.11152, Rethinking Verification in Agent Harnesses
  2610.34577, SymGen 2311.09188, FinTagging 2505.20650, error bars 2411.00640. Also works
  found by search: 2612.04570, 2508.17536, 2611.32606, HiFi-KPI 2502.15411 and others.
- **More than the abstract**: Show Your Work 2611.24990 (paper source and protocol in
  the Filing-Evidence repository); NumTrace 2610.34887 (README, rules, results); the
  Hugging Face blog post of 11 December 2026 (in full); the code of `edgar-pit`,
  `edgartools`, Filing-Evidence, `crossfoot`, `numaudit`, NumTrace, FinTagging,
  FiNER-139, Ettin and `sec-edgar-mcp`.

Second pass (21 December 2026, after the owner allowed arXiv and the ACL Anthology): a
sub-agent of the coding session read these **in full**:

- the nine arXiv papers the first pass could not open: 2612.13402, FinVerify 2611.20423,
  FinVeriQA 2611.25071, 2607.28576, 2612.19424, 2608.19626, 2607.11414, BudgetVerify
  2609.33052 and 2610.04642;
- the two ACL quantisation studies, 2025.emnlp-main.479 and 2026.uncertainlp-main.37;
- 2611.04375, which it found in FinVerify's references.

The agent then checked the key quotes word for word against the downloaded texts.

**Still not read:**

- SSRN 7415198. SSRN refuses automated access with HTTP 403, so the owner needs to open
  it in a browser.
- The EMNLP 2026 papers MoCA-Agent and "Verify, Then Argue". Only their titles and
  abstracts have been read.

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

8. **The outcome of Study 1 has a close precedent.** 2611.04375 ("LLM-Generated
   Investment Research Memos Need Validation") checks 1,440 memos from four agent
   configurations against filings. Its abstract: "roughly four in ten memos contain at least
   one claim contradicted by official filings". It differs from Study 1 in four ways:
   - "These are rule-based checks on the extracted evidence, not a test of XBRL tag
     identity";
   - "The study evaluates four complete agent configurations under one prompt in one
     domain";
   - on checking and revising: "We do not implement or evaluate this loop in the current
     study";
   - it has no token cap, no placebo and no numbers by reference.

   **Public text never claims that AddsUp is the first to measure contradicted numbers in
   LLM-written financial analyses.** The report cites 2611.04375 as the nearest work.
9. **The arms have precedents on other tasks, none matched by tokens against a checker in
   the loop.**
   - 2612.13402 compares vote, discussion and cascades on FinQA and TAT-QA, priced in
     dollars, with no arm matched by tokens and no checker in a loop. On models: "Each
     model runs at its minimum API reasoning setting, fixed across Single, Vote, and
     Discussion".
   - 2607.28576 compares at equal token cost on maths: "No method is reliably better than
     repeated sampling at equal cost anywhere".
   - Placebo feedback has two precedents. 2612.19424: "The gap did not fall when the
     verdicts stopped carrying information". 2608.19626 uses a "density-matched placebo"
     on test generation.

   V1 against VS and V5P against V5 stay in Study 1, as replications on a new task.
10. **Quantisation studies measure accuracy or exact recall of planted values, not filed
    numbers.**
    - 2025.emnlp-main.479 measures retrieval under 4-bit. Its RULER task requires the model
      to "precisely extract the correct value without partial matching".
    - 2026.uncertainlp-main.37 measures only accuracy and agreement.
    - FinVeriQA runs every model at 4-bit and does not vary it: "All models are 4-bit
      quantized through Ollama, and results may differ at full precision".

    Gap (b) stands, worded narrowly: exact copying of numbers from filings in written
    analyses.

## The four gaps

| Gap | Verdict | Evidence |
|---|---|---|
| One measure across design, training and serving, on written analyses with many numbers | Not found | Design studies score QA, multiple choice or code; none varies training or serving (2612.13402 read: neither varied). The outcome alone is anticipated by 2611.04375 (finding 8) |
| Wrong numbers under quantisation (exact copying of filed numbers) | Not found | Quantisation studies measure task accuracy (8-bit "~0.8% drop", 4-bit "up to 59%"), agreement, safety; Show Your Work names quantisation only as a limitation; 2025.emnlp-main.479 tests exact recall of planted values, not filed numbers (finding 10) |
| How often a verdict flips between first-filed and restated values | Not found, partly anticipated | NumTrace keeps the first-filed value and has one restated question but drops split-affected quarters and reports no flip count; `edgar-pit` versions values but evaluates no LLM. Unread: SSRN 7415198 |
| Public set linking a number in a sentence to concept, period, unit and scale | Partly covered | HiFi-KPI (no scale field), FiNER-139, FinTagging (concept only) |

Wording for public text: "we found no work that applies one deterministic measure to
design, training and serving choices on written analyses with many numbers". Never "the
first to measure contradicted numbers" (finding 8).

## Conclusion

No study done in the same form was found, so the stop-and-ask of rule 14 is not
triggered. The nearest work is 2611.04375 (finding 8), and the owner should read it before
tagging the Study 1 registration (`HUMAN_TODO.md`). Study 1 combines a known outcome
(2611.04375) with arms known from other tasks (findings 4, 5 and 9), and adds:

- a token cap;
- a deterministic XBRL checker as the outcome, and in arm V5's loop;
- numbers by reference (V6);
- the restated-value basis.

Studies 2 and 3 are unchanged: finding 3 for Study 2, finding 10 for Study 3.

One item remains, SSRN 7415198 (gap c). Once it is read, the expected ending is "answered
by 2611.04375 and 2612.13402: we replicate with new factors". Until then:

open
