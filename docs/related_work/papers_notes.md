# T001 related-work notes: papers (AddsUp)

Collected 2026-12-21. Access: huggingface.co (paper API = title + abstract only), github / raw.githubusercontent.com,
ACL Anthology XML from the acl-org/acl-anthology GitHub repo (titles + abstracts). arxiv.org, aclanthology.org, ssrn.com and
sec.gov are blocked. Unless a line says otherwise, **only the abstract was read**. Quotes are exact from the source.
Gap labels: (a) one measure across design, training and serving on many-number written analyses; (b) wrong numbers or
broken exact copying under quantisation; (c) count of verdict flips between first-filed and restated values; (d) public
dataset linking a number in a sentence to concept, period, unit and scale.

Raw files: `(session scratch) rw/*.json`, `(session scratch) rw/new_*.json`, `(session scratch) rw/extra/*.json` (HF API); `(session scratch) rw/search/*.json` (HF searches);
`(session scratch) rw/acl/*.xml` (Anthology); `(session scratch) rw/repos/{numtrace,filing-evidence,hfblog}`; `(session scratch) rw/repos/fintagging_README.md`,
`(session scratch) rw/repos/hifi_card.md`.

---

## A. Listed items

### 2608.10213 — VeriFin: A Neurosymbolic Framework for Verifying LLM-Generated Financial Claims
- Date: 2026-08-10. Read: abstract (HF). No repo listed.
- Grounds operands "in filed XBRL facts", derives calculations from question, linkbases or metric definitions, checks claims "using Z3".
- New benchmark "XBRLFiling, a new 600-question benchmark constructed from 10-K filings of 28 U.S. companies", plus FinanceBench.
- "VeriFin accepts none of the incorrect claims, whereas the baselines accept 6 to 92 incorrect claims on XBRLFiling's 600 claims and 4 to 21 incorrect claims on FinanceBench's 67 claims."
- Solver feedback for repair: "up to 69.9% recovery among true catches".
- QA-style (one claim per question), not long written analyses. No serving/quantisation, no restatement handling stated.
- Relevance to AddsUp: closest prior work for the checker itself (XBRL-grounded claim verification) and for "checker feedback + one revision" arm; does not touch (a)–(d) directly.

### 2611.20423 — "FinVerify"
- HF API: "Paper not found". HF search for "FinVerify" returned only 2606.00660 *FineVerify* (agentic search self-verification; unrelated). Not read. Could not confirm title or existence.
- Relevance to AddsUp: unknown — must be checked on arxiv.org by someone with access.

### 2606.03031 — AUDITFLOW: Executable Symbolic Environments for Structured Financial Reporting Verification
- Date: 2026-06-02. Read: abstract (HF).
- Symbolic environment from "a static US-GAAP taxonomy graph and a dynamic XBRL filing graph", typed tools for fact retrieval, taxonomy traversal, numerical checking, rule evaluation.
- Multi-agent: two junior auditors + senior auditor resolving disagreements; evidential aggregation.
- "AuditFlow reaches 82.09% joint audit accuracy under GPT-5.5, outperforming the strongest baseline by 14.93 points."
- "Removing deterministic checks drops accuracy to 17.91%".
- Task = audit-rule verification of filings (FinAuditing FinMR), not checking LLM-written analyses.
- Relevance to AddsUp: supports the design premise that a deterministic checker does the work (specialists+aggregator arm analogue); not (a)–(d).

### 2611.25071 — "FinVeriQA"
- HF API: "Paper not found"; HF search "FinVeriQA" returned nothing. Not read.
- Relevance to AddsUp: unknown.

### 2611.24990 — Show Your Work: Can Small Open Models Read SEC Filings with Evidence a Machine Can Check?
- Date: 2026-11-18. Read: abstract (HF), dataset card (HF `pramana-research/filing-evidence`), code README, PROTOCOL.md excerpt and parts of `paper/main.tex` (intro, related work, setup, error analysis, limitations) from GitHub `pramana-research/filing-evidence`. Full text available in that repo.
- "a benchmark of 1,000 questions over 90 recent 10-K and 10-Q filings of 45 US companies, with answer keys taken from the filers' inline XBRL tags."
- Ten 7–21B open models on one RTX 4090 with vLLM 0.33.0; setups plain / check-and-retry / reasoning.
- "between 16 and 167 answers per 1,000 give a wrong value for an answerable question and still pass every check. In the plain setup, 57% of these are scale or unit errors and 30% take another period or column of the right line."
- "Retrying after a failed check raises accuracy by up to 3.9 points but never reduces them."
- Serving precision mixed by design: bf16 where it fits, otherwise "FP8 (weights quantised by vLLM at load)" (Phi-4, Gemma-3-12B); gpt-oss-20b native MXFP4. Limitations: "Model versions and quantisation may affect results." — i.e. quantisation is a confound, **not** studied.
- Gold rows carry "value, scale, unit, period, evidence page and line"; slice S6 = "Numbers in prose" (facts inside a sentence of ≥20 words).
- Relevance to AddsUp: closest on the serving side (self-served small open models, vLLM, consumer GPU, XBRL gold) and on the error taxonomy (scale/unit, wrong period/column) that the linker should target; partial overlap with (d) (gold has value/scale/unit/period per question, but it is a QA benchmark, not a sentence-number linking dataset); does **not** fill (b).

### 2605.00914 — The Cost of Consensus: Isolated Self-Correction Prevails Over Unguided Homogeneous Multi-Agent Debate
- Date: 2026-04-29. Read: abstract.
- N=10 homogeneous agents (Qwen2.5-7B, Llama-3.1-8B, Ministral-3-8B), R=3 rounds, GSM-Hard and MMLU-Hard; includes "a stochastic noise control that injects rationales from unrelated problems".
- Failure pathways: "modal adoption up to 85.5%", "vulnerability rate up to 70.0%", "oracle gap up to 32.3 percentage points".
- "debate consumes 2.1-3.4times more tokens (up to 28,631 tokens per problem) than self-correction for equal or lower accuracy."
- Not token-matched; not financial; no checker.
- Relevance to AddsUp: design study — debate arm vs fresh-context/self-revision; noise-control idea is a cousin of the shuffled-verdict placebo.

### 2508.11152 — AlphaAgents: Large Language Model based Multi-Agents for Equity Portfolio Constructions
- Date: 2025-08-15. Read: abstract.
- Role-based multi-agent system for stock selection; evaluated on stock-picking performance vs benchmarks under risk tolerances.
- No numeric-accuracy measure, no token matching stated.
- Relevance to AddsUp: motivates the specialists+aggregator analyst design; no bearing on (a)–(d).

### 2607.28576 — "self-review vs repeated sampling"
- HF API: "Paper not found". Searches ("self-review versus repeated sampling", "self-review or more samples verification compute budget") did not surface it. Not read.
- Nearest found (not the listed paper): 2606.19808 *Think Again or Think Longer? Selective Verification for Budget-Aware Reasoning* (2026-06-18, abstract): "an 8,192-token initial solve reaches 76.0% accuracy with 28% fewer total model tokens" than selective verification; "Self-Consistency@5 improves accuracy at about five times the realized token cost". Bears on fresh-context review vs token-matched vote; not financial.

### 2610.34577 — Rethinking Verification in Agent Harnesses (17 designs)
- Date: 2026-10-25. Read: abstract.
- "We compare 17 designs across seven frontier coding models on Terminal-Bench (TB) and SWE-bench Verified (SWE)".
- Four layers: initial instructions, mid-turn reminders, completion gates, independent review.
- Independent critic review: "improving average accuracy by 5.9-9.5 percentage points on TB and 3.9-6.6 on SWE at 1.13-1.25 and 1.00-1.04 times baseline cost".
- Coding tasks; cost reported but designs not token-matched per se.
- Relevance to AddsUp: design study precedent (many verification designs, cost-accounted) — fresh-context review arm; no financial numbers.

### 2311.09188 — Towards Verifiable Text Generation with Symbolic References (SymGen)
- Date: 2023-11-15. Read: abstract.
- LLM "interleave[s] its regular output text with explicit symbolic references to fields present in some conditioning data (e.g., a table in JSON format)".
- Goal: easier manual verification; "LLMs are able to directly output text that makes use of symbolic references while maintaining fluency and accuracy."
- No constrained decoding or automatic numeric checker mentioned in abstract.
- Relevance to AddsUp: direct precedent for the "numbers by reference" arm (cite it; AddsUp adds a renderer + constrained decoding + measured contradiction rate).

### 2612.13402 — "What Do Extra LLM Calls Buy?"
- HF API: "Paper not found"; HF searches by title words, "voting discussion financial question answering cost", "voting versus discussion financial benchmarks", "majority vote debate token budget financial" did not surface it. **Not read.** The key questions (is any arm token-matched; is a checker in the loop) **could not be answered** from accessible sources.
- Relevance to AddsUp: potentially the closest competitor for the design study; must be read on arXiv before claiming (a).

### 2610.34887 — NumTrace: Auditing the Number Provenance of Financial Analyst Agents
- Date: 2026-10-26. Read: abstract; GitHub `Layton2617/numtrace` README, `step1/RULES.md` (statements section), `step1/data/statements/README.md`, `step1/reimpl/GOLD_SPEC.md` (grep), `docs/results/step1_opus_cli_2026-10-05.md` (head).
- "540 questions over 2,163 SEC EDGAR documents"; three verdicts per claim: value, binding (entity, concept, period, unit, scope), support (cited passage prints it).
- "RNWA errors make up 67.5-81.8% of each agent's failing claims." On 13F co-filing questions "about 91% of claims pass the value check, but fewer than half pass the binding check."
- 216 reference-answer rules (22 authoritative, 194 design conventions), each listed. Frozen snapshot; freeze date 2026-10-02.
- Restatements: reference uses latest filing; "A restated value keeps the first-filed value in `original`"; same-quarter-last-year uses split-adjusted comparative with "restated_comparative trap". But "14 EPS quarters whose figure was later changed by a stock split or restatement" were **not asked**, and "WMT FY2025Q1 is the only selected question with a restated value". No count of verdicts flipping between first-filed and restated values (the `verdict_changes.csv` is about scorer fixes, not restatements).
- Gold rows include concept, period, unit, scale/printed, anchors into the filing — a number-to-fact binding, but for answers to templated questions; evaluation-only ("Please do not train on it").
- Relevance to AddsUp: closest to the checker's binding verdict (concept/period/unit) and partly to (c) (keeps first-filed vs latest, avoids restated items rather than counting flips) and (d) (number ↔ concept/period/unit/scale, but as QA gold, not a training set). Single-agent audits of three frontier agents; no design/training/serving comparison.

### 2612.19424 and 2608.19626 — placebo / shuffled feedback
- Both: HF API "Paper not found"; searches ("shuffled feedback placebo", "placebo feedback self-correction", "random feedback control self-refine", "verifier feedback shuffled control revision", "placebo verifier") did not surface them. Not read.
- Closest found instead: *Verify, Then Argue* (EMNLP 2026 industry, below) — "Reassigning labels to the wrong claims lowers the decision to the same extent" (a shuffled-label control); 2605.00914 noise control (above); 2607.14167 *Structured Feedback Improves Repair in an LLM Agent Loop* (2026-07-15, abstract): feedback with location, observed value and admissible alternatives "raises terminal success from 14/50 to 36/50 for Qwen2.5-Coder-14B"; "feedback containing only the location and observed value remains near the raw diagnostic baseline" (feedback-content ablation, not a shuffled placebo).
- Relevance to AddsUp: placebo (shuffled checker verdicts) arm — prior shuffled-label evidence exists in at least one 2026 paper.

### 2607.11414 — probes on financial answers
- HF API: "Paper not found"; searches ("probes financial answers hallucination", "linear probe hallucination financial question answering", "probing hidden states numerical errors financial") did not surface it. Not read.
- Adjacent: 2602.07812 *LLMs Know More About Numbers than They Can Say* (abstract): linear probe recovers numbers "with relative error of about 2.3% (on restricted synthetic text) or 19.06% (on scientific papers)". Not financial.

### 2609.33052 — BudgetVerify
- HF API: "Paper not found"; search "BudgetVerify" and "budget-aware verification" did not surface it. Not read.

### 2610.04642 — probes
- HF API: "Paper not found". Not read.

### 2505.20650 — FinTagging: An LLM-ready Benchmark for Extracting and Structuring Financial Information
- Date: 2025-05-27. Read: abstract; GitHub README (`The-FinAI/FinTagging`). HF datasets are gated (not read).
- "first full-scope, table-aware XBRL benchmark"; subtasks FinNI (extract numeric entities and their types) and FinCL (link to "the full 10k+ US-GAAP taxonomy").
- LLMs "struggle with fine-grained concept alignment, particularly in disambiguating closely related taxonomy entries."
- Abstract/README describe concept linking only; period, unit and scale linking are not mentioned.
- Relevance to AddsUp: partial overlap with (d) (number → concept) and with the linker task; not period/unit/scale, not "number masked" ranking.

### 2411.00640 — Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations
- Date: 2024-11-01. Read: abstract.
- Questions as draws "from an unseen super-population"; formulas for analysis, paired model differences and experiment planning (power).
- Relevance to AddsUp: methods reference for pre-registration, clustered/paired SEs and power for all three studies.

### 2612.04570 — Does Multi-Agent Debate Beat Sampling? Correction, Dependence and Measurement Error
- Date: 2026-12-02. Read: abstract.
- Compares debate "with equal-call sampling and matched private revision" on six open models, four reasoning benchmarks.
- "debate beats equal-call sampling only for Qwen3.8 on MATH at a 4,096-token limit, by 3.1 points. It does not beat matched private revision. Doubling Qwen3.8's token limit reduces its debate advantage to 0.5 points."
- Re-running published pipelines: parser and seed/chat-template fixes change conclusions ("turns an apparent DMAD gain into a 3.9-point loss").
- Matched by calls (and a token limit), not explicitly by tokens; reasoning benchmarks, no checker, no finance.
- Relevance to AddsUp: debate vs token-matched vote vs fresh-context/private revision arms; also a caution that scoring/parsing errors drive results (supports deterministic checker).

### 2508.17536 — Debate or Vote: Which Yields Better Decisions in Multi-Agent Large Language Models?
- Date: 2025-08-24. Read: abstract. Code: github.com/deeplearning-wisc/debate-or-vote (not read).
- "Majority Voting alone accounts for most of the performance gains typically attributed to MAD."
- Debate modelled as a martingale: "debate alone does not improve expected correctness".
- Relevance to AddsUp: motivates the token-matched majority-vote arm as the baseline debate must beat.

### HF blog, 11 Dec 2026 — "Swarms, Solos, Messageboards, and Artifactory: When does it help to let a swarm talk?"
- Found in `huggingface/blog` (`training-swarms-part-2.md`, `_blog.yml` date "December 11, 2026", authors burtenshaw, kashif). Read: full post (≈3,150 words).
- Uses the "equal-budget ladder" of 2611.32606 (He et al.): level 1 beat one attempt, level 2 beat token-matched majority vote, level 3 beat token-matched pass@n.
- Quotes from He et al.: on six benchmarks with shared information, "debate, a shared blackboard and a coordinator agent all scored at or below the token-matched vote for Qwen3.5-9B". HiddenBench: fact forwarding "95.9%"; blackboard "36.9%".
- Own laptop run: one 4-bit GGUF Qwen3-4B-Instruct-2507, 60 HiddenBench questions, 64/128-token caps split equally across four agents; "hidden-board control" charges the same tokens but hides the messages.
- Split evidence: board beat vote by "16.7 percentage points, with a paired 95% interval from +3.3 to +30.0"; shared evidence: "18.3 points (paired 95% interval +6.7 to +30.0)"; hiding the board "reduced the score from 29 to 17".
- Multiple-choice answers, no numbers checked, no checker feedback.
- Relevance to AddsUp: strongest precedent for token-matched vote vs debate (design arms) and for a same-token "hidden" control (analogous to the placebo arm). Not (a)–(d).

### 2611.32606 — Recursive Collective Intelligence: Emergence on an Equal-Budget Ladder in Multi-Agent LLM Systems (surfaced via the blog)
- Date: 2026-11-24. Read: abstract.
- Grades groups against "a single agent, a compute-matched majority vote, and compute-matched pass@n".
- "forwarding split facts lifts groups above pass@n at three model scales, by about a third at 27B"; hubs "improve accuracy by 18 percentage points".
- Relevance to AddsUp: token/compute-matched comparison protocol for design arms; not financial, no checker.

### EMNLP 2026 main 478 — MoCA-Agent: A Market-of-Claims Code Agent for Financial and Numerical Reasoning
- Read: abstract (Anthology XML `2026.emnlp.xml`, id 2026.emnlp-main.478).
- Replaces "free-form multi-agent debate with claim-level verification"; typed atomic claims, trader agents buy/sell claims, then a code-aware verifier "with at most one market-aware repair round".
- Fixed Qwen3.6-27B backbone: "78.3% on FinQA, 76.0% on FinanceMath, 71.2% on MultiHiertt, 86.9% on ESGenius, and 85.6% average on FinChart-Bench."
- QA benchmarks; no token matching stated; no XBRL.
- Relevance to AddsUp: design arms (specialists + aggregator, verifier + one repair); claim-level aggregation in finance. Not (a)–(d).

### EMNLP 2026 industry 243 — Verify, Then Argue: Claim Verification in Investment Agent Debates
- Read: abstract (2026.emnlp-industry.243).
- Venture-capital deal screening with multi-agent debate plus claim verification labels.
- "verification changes the agent's final investment decision but not its reasoning."
- "agents are insensitive to which claim a verification label is attached to. Reassigning labels to the wrong claims lowers the decision to the same extent."
- Relevance to AddsUp: direct prior evidence for the **placebo (shuffled checker verdicts)** arm — a shuffled-label control has been run in a finance-agent setting (decisions, not numeric accuracy).

### ACL 2025.emnlp-main.479 — Does quantization affect models' performance on long-context tasks?
- Read: abstract (Anthology XML `2025.emnlp.xml`).
- "9.7K test examples, five quantization methods (FP8, GPTQ-int8, AWQ-int4, GPTQ-int4, BNB-nf4), and five models".
- "8-bit quantization preserves accuracy (~0.8% drop), whereas 4-bit methods lead to substantial losses, especially for tasks involving long-context inputs (drops of up to 59%)."
- "Llama-3.1 70B experiences a 32% performance drop on the same task" (BNB-nf4).
- Task accuracy, not number copying or numeric hallucination.
- Relevance to AddsUp: serving study (16-bit vs 4-bit AWQ); prior for "8-bit ≈ safe, 4-bit not" on long inputs. Partly bears on (b) but does not measure wrong numbers.

### ACL 2026.uncertainlp-main.37 — Does Quantization Change What Agreement Means? A Paired Audit of Homogeneous LLM Panels
- Read: abstract (Anthology XML `2026.uncertainlp.xml`).
- Five-response panels, FP16 vs 4-bit NF4, Qwen2.5-3B and Phi-3.5-mini, 300 TruthfulQA + 300 GSM8K.
- "quantization reduces GSM8K panel accuracy by 10.5 percentage points for Qwen2.5-3B and 6.3 for Phi-3.5-mini. The probability that all five responses are wrong rises by 9.0 and 5.0 points."
- "Quantization can therefore reduce panel reliability without consistently pushing all members toward the same wrong answer."
- Relevance to AddsUp: serving × design interaction (majority vote under quantisation); not number copying (b).

### SSRN 7415198 — point-in-time SEC data working paper
- ssrn.com is blocked; not read. Note only. (Context: the open-source `edgar-pit` repo already in `(session scratch) rw/repos/` keeps "every restatement ... as a new version" with `restatement_kind` split_adjustment vs revision — README head read; it is data infrastructure, not an LLM evaluation.)

---

## B. Additional works found by targeted searches (2025–2026 unless noted)

### 2502.15411 — HiFi-KPI: A Dataset for Hierarchical KPI Extraction from Earnings Filings (2025-02-21)
- Read: abstract + HF dataset card `AAU-NLP/HiFi-KPI`.
- "~1.8M paragraphs and ~5M entities, each linked to a label in the iXBRL-specific calculation and presentation taxonomies."
- Card fields per entity: character span, "label: iXBRL-based tag", "start_date_for_period / end_date_for_period", "currency/unit", "value". No explicit scale field listed (value given; scale would be derivable from span text vs value).
- Paragraph-level, from 10-K/10-Q, CC BY 4.0. Lite subset "2.5K-instance"; LLMs "reach 0.440 F1 on structured extraction"; "extraction errors primarily relate to dates" (dataset-card abstract).
- Relevance to AddsUp: **largest overlap with (d)** — a public dataset linking numbers in filing text to concept + period + unit (+ value). Differences: filer-tagged text (not LLM-written sentences), paragraph not sentence, scale not an explicit label, not framed as masked-number fact ranking.

### 2203.06482 — FiNER: Financial Numeric Entity Recognition for XBRL Tagging (2022)
- Read: abstract. "FiNER-139, a dataset of 1.1M sentences with gold XBRL tags", 139 entity types; numbers replaced by shape/magnitude pseudo-tokens helps BERT.
- Relevance: (d) concept-only, sentence-level; no period/unit/scale. Linker baseline precedent (SEC-BERT).

### 2510.08886 — FinAuditing (2025-10-10)
- Read: abstract. Taxonomy-aligned multi-document XBRL benchmark (FinSM/FinRE/FinMR); "accuracy drops of up to 60-90%" over hierarchical multi-document structures. Relevance: checker context; not (a)–(d).

### 2411.05764 — FinDVer (2024)
- Read: abstract. "2,400 expert-annotated examples" of claim verification over long hybrid financial documents. Relevance: claim verification precedent; human-written claims, not XBRL.

### 2508.05201 — FAITH: intrinsic tabular hallucinations in finance (2025)
- Read: abstract. Masked span prediction over S&P 500 annual reports to measure hallucination. Relevance: masked-number framing resembles the linker's masked setup but predicts the value, not the fact identity.

### 2610.19432 — Recognition Is Not Grounding: MULTIFINGROUND (2026-10-14)
- Read: abstract. Multilingual (EN/FR/GR) FY2025 reports of 90 issuers, "traceable fact-level annotations"; models "achieve 97.3-99.4% concept recognition accuracy, yet miss at least one target fact in 26.6-41.9% of correctly recognized groups". Relevance: (d)-adjacent (fact-level grounding), not US/XBRL sentence linking.

### EMNLP 2026 main 357 — Provenance Before Prose: Claim-Locked Reporting for Statistical Text Generation
- Read: abstract. Fixes "the evidence source, numbers, direction, and allowed language strength of each reportable claim before the LLM writes connective wording"; hybrid template "reproduces only 61.1% of report-visible numerical content across seeds"; claim-locking improves reproducibility "by 37.4 and 20.5 points". Code on GitHub.
- Relevance: close cousin of the "numbers by reference" arm (fMRI/RCT reports, not finance; reproducibility not contradiction rate).

### EMNLP 2026 industry 104 — FINSTRUCT: LLM-Based Logical Structure Recovery for Financial Filings
- Read: abstract. Predicts "nine structural fields for each reported fact" (section, row, column, period, currency, …) on "1,493 manually annotated facts from five UK FRS 102 filings". Relevance: (d)-adjacent (fact → period/currency context), UK filings, small.

### Quantisation papers (bearing on (b))
- 2026.emnlp-main.1828 *When Quantization Preserves Accuracy but Not Evidence* (abstract): W4A4KV4 can preserve accuracy but "substantially weaken answer-supporting rationales" (medical MCQ).
- 2026.emnlp-main.2059 *Quantization Inflates Reasoning* (abstract): INT4/INT3 "can preserve accuracy but increase reasoning-token usage" incl. agentic tool-use benchmarks.
- 2026.emnlp-main.2180 *UniComp* (abstract): "factual recall is largely preserved while multi-step reasoning, multilingual, and instruction-following capabilities degrade".
- 2026.emnlp-industry.37 *Quantization Breaks the Format* (abstract): GGUF Q2_K–Q8_0 chat-format safety; "Llama-3.2-1B reaches 75.3% ASR-R at Q2_K (+26.9 pp vs. Q8_0)".
- 2026.emnlp-industry.178 *Displacement Is Not Direction* (abstract): KLD vs BF16 correlates with score across cohorts but "among quantizations retaining at least 99% of measured BF16 composite quality, KLD provides no dependable ranking signal".
- 2026.emnlp-main.786 *Conformalized LLMs under Configuration Shift* (abstract): weight quantisation as a shift axis eroding conformal coverage.
- 2601.14277 *Which Quantization Should I Use? … llama.cpp on Llama-3.1-8B-Instruct* (abstract): GGUF 3–8 bit on reasoning, knowledge, instruction-following, truthfulness benchmarks.
- 2505.11574 *Quantization Meets Reasoning* (abstract): PTQ (AWQ, GPTQ, SmoothQuant) math drops "up to 69.81%"; PTQ "disproportionately elevates method and execution errors".
- 2409.11055 (2024): quantised larger models beat smaller FP16 "except for hallucination detection and instruction following".
- 2611.26157 *NariQ* (abstract): existing ≤3-bit quants "solve at most 72% as many tasks as BF16 on DeepSWE"; 2605.20315 *Mix-Quant*; 2611.13410 *SteerDistill*: agentic/tool-use quantisation, task success only.
- None measures wrong numbers in generated prose or exact copying of numbers from tool results / filings.

### Design-side extras
- 2026.emnlp-main.2642 *AgentAuditor* (abstract): reasoning-tree adjudication beats majority vote "with gains of up to 5% absolute accuracy while remaining token-efficient".
- 2026.emnlp-main.1689 *Consensus Drift* (abstract): symbolic majority vote as null control; semantic aggregation lets salient minority override.
- 2609.35832 *When Should LLMs Trust Their Own Revisions?* (abstract): 29 open models; refinement "changes 19.1% of initially correct answers into wrong ones" (Llama-3.1-8B, GSM8K) — relevant to "checker feedback + one revision" harm accounting.

### Searches that returned nothing relevant
"XBRL numeric hallucination", "quantization numerical hallucination", "quantization financial", "quantization copying numbers tool output", "restatement XBRL" (only FiNER, VeriFin, unrelated), "financial restatement LLM evaluation point-in-time", "financial numeral entity linking dataset". ACL XML (2025.emnlp, 2026.emnlp, 2026.uncertainlp) cross-searched for quantisation × (hallucination|faithful|factual|financ|numer|copy|tool) and XBRL × (link|tag|period|unit|scale|restat|amend): no paper on quantisation-induced wrong numbers in finance, and none on restatement verdict flips.

---

## Gap verdicts (caveat: mostly abstracts only; nine listed arXiv ids could not be read at all — 2611.20423, 2611.25071, 2607.28576, 2612.13402, 2612.19424, 2608.19626, 2607.11414, 2609.33052, 2610.04642 — and any of them could change a verdict)

**(a) One measure across analyst design, training and serving, on many-number written analyses — NOT FOUND (with an important unread item).**
Evidence: every design paper found (2612.04570, 2508.17536, 2605.00914, 2610.34577, He et al. 2611.32606 + HF blog 11 Dec 2026, MoCA-Agent, Verify Then Argue) uses QA/MCQ/coding accuracy, and none also varies training or serving. Financial checkers (VeriFin, AUDITFLOW, NumTrace, Show Your Work) score QA answers and at most vary model or setup (Show Your Work: plain / check-retry / reasoning on self-served open models, the nearest overlap). Caveat: 2612.13402 ("What Do Extra LLM Calls Buy?", voting and discussion on financial question sets) was not readable; whether it token-matches arms or has a checker in the loop is unknown. Its description suggests question sets, not written analyses. Safer wording: "we found no work that applies one deterministic measure to design, training and serving choices on many-number written analyses".

**(b) Wrong numbers under quantisation (exact copying of filed numbers) — NOT FOUND; adjacent work exists.**
Evidence: quantisation studies measure task accuracy (2025.emnlp-main.479: 8-bit "~0.8% drop", 4-bit "up to 59%" on long context), panel agreement (2026.uncertainlp-main.37), rationale support (2026.emnlp-main.1828), token inflation, safety, KLD fidelity, agentic task success (NariQ, SteerDistill, Mix-Quant). None counts wrong numbers in prose or exact copying of numbers from tool results or filings. Show Your Work runs FP8/MXFP4 for some models but explicitly leaves quantisation unstudied ("Model versions and quantisation may affect results"). Caveat: abstracts only. Full texts could contain numeric-copy sub-analyses.

**(c) Count of how often a verdict flips between first-filed and restated values — NOT FOUND; partly anticipated.**
Evidence: NumTrace (code read) stores the first-filed value in `original`, uses the latest filing as reference, and includes a "restated_comparative trap". But it drops restated/split EPS quarters ("14 EPS quarters … not asked") and has one restated question. It reports no flip count. VeriFin and Show Your Work use one filing version. edgar-pit (tool, README) versions restatements but evaluates no LLM. SSRN 7415198 is unreadable. Caveat: if the SSRN paper or a full text counts flips, this changes.

**(d) Public dataset linking a number in a sentence to concept, period, unit and scale — PARTLY COVERED.**
Evidence: HiFi-KPI (2025, public, CC BY 4.0) links ~5M numeric entities in filing paragraphs to iXBRL label + period start/end + currency/unit + value (no explicit scale field listed). FiNER-139 (2022) links sentence tokens to 139 XBRL concepts only. FinTagging (2025) links to the full US-GAAP taxonomy (concept only per abstract/README). NumTrace and Filing-Evidence gold rows carry concept/period/unit/scale (or value/scale/unit/period + evidence line) but are QA evaluation sets. NumTrace says not to train on it. FINSTRUCT does UK filings with nine structural fields. So the claim "not found" is **too strong**. Defensible novelty: sentence-level links that include scale explicitly; numbers in LLM-written analyses rather than filer text; and the masked-number ranking setup over (tag, period, unit) candidates. Cite HiFi-KPI and FiNER as the nearest prior datasets.

---

## T001 related-work pass 2: full texts (arXiv, ACL Anthology), 21 Dec 2026

Access this pass: arxiv.org (abs pages + PDFs) and export.arxiv.org (API) and aclanthology.org reachable;
**papers.ssrn.com refused** (HTTP 403, Elsevier/Cloudflare "Content Blocked ... automated script" page,
for papers.cfm and Delivery.cfm, with and without a browser-like user agent). PDFs converted with
`pdftotext` (poppler). Downloads were kept in the session's scratch space, not in the repository.
Every quote below was checked as a verbatim substring of the pdftotext output (whitespace normalised;
small caps such as "O NE RULER" render with spaces). Section names come from the paper's own headings.

Gaps (RELATED_WORK.md, "The four gaps"):
(a) one measure across design, training and serving, on written analyses with many numbers;
(b) wrong numbers under quantisation (exact copying of filed numbers);
(c) how often a verdict flips between first-filed and restated values;
(d) public set linking a number in a sentence to concept, period, unit and scale.

All nine listed arXiv ids exist and their titles match the names given in the plan (details below).

---

## 2612.13402 — What Do Extra LLM Calls Buy? A Break-Even Analysis of Voting, Discussion, and Cascades in Financial Numerical QA
- First author Haoxuan Zhu (7 authors, Capital University of Economics and Business). v1 8 Dec 2026. **Full text read.**
- Key questions answered:
  - *Token-matched arms?* **No.** Arms run at their own cost and are compared in USD (API spend + priced error
    rework). Vote = 3 calls, discussion = 3 agents x 2 rounds; Table 1 reports cost multiples vs single
    (e.g. GLM vote 1.56x, discussion 3.66x). The only "matched" control is vote vs its own first draw.
  - *Checker in the loop?* **No** revision loop with a checker. Agreement gates decide cascade escalation; an
    offline operand-grounding gate (App. J, dev only) forces escalation, it does not feed back to the model.
  - *Tasks:* FinQA (1,047 test) and TAT-QA (695 arithmetic); one number per answer, scored with tolerance
    (L0 0.5% relative) against gold answers, not against filings/XBRL.
  - *Training or serving varied?* **Neither.** Five API models at minimum reasoning setting. (An L2 logistic
    router is fitted in an appendix panel; no model is trained or fine-tuned; no self-serving, no quantisation.)
- Quotes:
  - Abstract: "Five LLMs answer 1,047 FinQA and 695 TAT-QA questions with single calls, three-sample voting, and two-round discussion, and we test agreement-gated cascades frozen on FinQA dev."
  - Abstract: "Prior comparisons count calls or tokens, or price errors only for model and cascade choice, yet a deployment pays both for API calls and for fixing remaining errors."
  - §3.2 Models: "Each model runs at its minimum API reasoning setting, fixed across Single, Vote, and Discussion."
  - §5.1 Spending More Buys Repetition: "voting shifts accuracy by only −0.10 to +0.67 points over the matched first sample across all five models"
  - App. J: "forced escalation whenever any reported operand was absent from the evidence text/table or failed arithmetic recomputation to the stated answer."
  - §7 Discussion and Conclusion: "cost-aware evaluations should set margins from error costs and compare against independent verification"
  - §8 Limitations: "deep neural routers or dedicated neural verifiers remain untested."
- Bearing: (a) closest design-side financial study, but QA single numbers, cost in dollars not a token cap, no
  checker feedback arm, no training/serving factor — does not fill (a). Supports finding 4 of RELATED_WORK
  (vote/discussion are replications) and adds a *financial* precedent: "63.5–100%" same-wrong majorities.
  (b)(c)(d): none.

## 2611.20423 — FinVerify: A Verification Framework for Financial Agents
- First author Mao Guan (4 authors). v1 16 Nov 2026. NeurIPS 2026 workshop "Who Verifies the Agents?". **Full text read.**
- Verifier, not a design/training/serving study. LLM (Claude Haiku 4.5) structures claims; deterministic validators
  + Z3 decide; Accept/Reject/Abstain. Benchmarks: Agent Finance Reasoning, FinQA, TAT-QA, FinanceBench-67, XBRLFiling.
  Has an as-of rule (`no_lookahead`: "available(d) ≤ as_of"). No restatement/amendment handling mentioned
  (grep for restat/amend: none). Fixed candidate sets; no revise loop.
- Quotes:
  - Abstract: "On XBRLFiling, FinVerify checks each answer against facts and calculation relationships filed with the United States Securities and Exchange Commission (SEC), achieving 99.8% precision and 97.0% decision accuracy"
  - §4 Experimental Setup: "Every verifier judges the same fixed candidates over frozen evidence; candidates are generated once and never regenerated, controlling for candidate quality."
  - §4.2 Verifiers and metrics: "Every language-model step uses Claude Haiku 4.5"
  - §6 Limitations: "We neither compare against VeriFin nor ablate the temporal, comparability, and financial-model protocols"
- Bearing: checker-side precedent (XBRL facts + as-of + period/unit/scale comparability), next to VeriFin. (a) no;
  (b) no; (c) no (one filing version, no flips); (d) no (fitter assigns "period, unit, scale, entity, and accounting
  basis" per operand, but no released linking set).
- Its reference [15] led to the next item, which this pass judged the most important new find.

## NEW: 2611.04375 — LLM-Generated Investment Research Memos Need Validation (found via FinVerify ref. [15])
- First author Chenri Luo (4 authors, Columbia/NYU). v1 3 Nov 2026. NeurIPS 2026 workshop TAE. **Full text read.**
- 1,440 memos (4 agents x 30 companies x 12 quarters, 2023Q1–2025Q4), 77,272 extracted claims, each verified
  against the same official source bundle (10-Q/10-K, earnings release, ...). Five labels; "refuted" = directly
  contradicted. Memo-level "contamination" = at least one refuted claim.
- Quotes:
  - Abstract: "even with a refutation rate of just 1–2%, roughly four in ten memos contain at least one claim contradicted by official filings."
  - §3.2 Memo Generation: "Each memo is constrained to 900–1,200 words, excluding a 6–8 item metrics table."
  - §4.2 Source-based Verification: "These are rule-based checks on the extracted evidence, not a test of XBRL tag identity."
  - §6 Limitations and Future Work: "The study evaluates four complete agent configurations under one prompt in one domain."
  - §6: "Official materials can differ in timing, accounting basis, reporting scope, and later amendment."
  - §6 (on a verify-and-revise loop): "we have not tested whether it reduces memo-level contamination."
  - §4.4 Quality Control and Human Audit contains unfilled placeholders: "[X1] confirmed the automated decision" (the verified-label audit numbers are missing in v1; the refuted-label audit, 188/200 = 94.0%, is filled).
- Bearing: **closest prior work to Study 1's outcome measure** — share of numbers/claims in LLM-written analyses
  of SEC filers that are contradicted by official filings. Differences: it compares four agent products (model +
  harness + access date confounded), not analyst designs; no token cap; no checker-feedback, placebo or
  by-reference arm (App. K proposes verify-and-revise: "We do not implement or evaluate this loop in the current study"); checker is rule-based
  evidence matching over a document bundle, explicitly not XBRL-tag-based; claims are all material statements,
  not only numbers; no training or serving factor. (a): anticipates the *outcome* on written analyses, not the
  cross-factor design. (c): mentions later amendment only as a limitation. (b)(d): none.
- Consequence for wording: AddsUp must not claim to be first to measure contradicted numbers in LLM-written
  financial analyses against filings; cite 2611.04375 (and its contamination metric) in Study 1.

## 2611.25071 — FinVeriQA: Financial Research Agents for Question Answering: Routing, Retrieval, MCP Tool Use, and Provenance-Aware Evidence Verification
- First author Meenakshi Rajpurohit (5 authors, San José State). v1 18 Nov 2026. **Full text read.**
- Component study of a prototype (router, Python calculator, RAG, Mistral-7B writer, code validator). Small test sets.
  Serves open models via Ollama (4-bit) on V100, A100, and one run on a Colab T4 — quantisation is a fixed
  condition, not a factor.
- Quotes:
  - Abstract: "a code validator checks that cited IDs exist and that numbers match computed notes"
  - Abstract: "a shared-evidence check (the kind our validator performs) catches 35% of the errors, whereas a check against the original passage catches 77%"
  - §1 Introduction: "connecting retrieval and XBRL to the agents is in progress"
  - §4 (Metrics and setup): "E5 ran Ministral 3 8B [67] with Ollama on a Colab T4"
  - Limitations and Ethics: "All models are 4-bit quantized through Ollama, and results may differ at full precision."
- Bearing: (a) no (one pipeline; no token-matched design arms; no XBRL checker yet). (b) no — names 4-bit as an
  untested limitation. Supports Study 1's choice of an independent checker (E8 corrupted-evidence result) and the
  "Python computes every number" idea (cousin of numbers-by-reference). (c)(d) none.

## 2607.28576 — Sample More, Reflect Less: Self-Refine and Reflexion Lose to Repeated Sampling at Equal Token Cost, from 1.5B to 7B
- First author Iliya Mirzaei (single author). v1 30 Jul 2026. **Full text read.**
- Seven methods (CoT, Plan-and-Solve, Self-Refine, Reflexion, forced Reflexion, Best-of-N self-verify, 3-agent
  debate) vs self-consistency **at matched generated-token cost** (baseline curve interpolated at each method's
  measured cost). Qwen2.5 1.5B/3B/7B, GSM8K and MATH-500, 150 questions each, CPU llama.cpp, 8-bit weights.
- Quotes:
  - Abstract: "No method is reliably better than repeated sampling at equal cost anywhere."
  - §2.3 Measuring cost: "We measure cost as the number of tokens the model generates, summed over every call a method makes for a single question."
  - §1 Introduction (Scope): "We study mathematical reasoning with automatically checkable answers on CPU hardware"
  - §6.5 Limitations: "Weights are stored at 8 bits. This is close to full precision for these model sizes, but it is not identical, and we cannot rule out that quantisation interacts with the methods differently."
- Bearing: (a) strong precedent for token-matched self-review/debate vs vote (Study 1 arms), on math, no external
  checker, quantisation explicitly not studied. Self-review vs vote at equal tokens is a replication target, not new.
  (b)(c)(d) none.

## 2612.19424 — When Do Explicit Verifier Verdicts Help LLM Agents? Evidence Quality and Repair in Self-Correction
- First author Ruide Yin (3 authors). v1 11 Dec 2026. **Full text read.**
- Generate-check-revise loop; varies how verifier output is shown, crossed with hidden degradation where scores
  are replaced by draws from the verifier's own score distribution (at the top level, verdicts carry no information
  — a placebo-like control). Domains: text detoxification and maths.
- Quotes:
  - Abstract: "Holding first attempts and verifier scores fixed, we vary only the presentation (no verifier output, raw scores and thresholds, or explicit verdicts, margins and cross-verifier agreement), cross it with a hidden degradation of the scores, and run the full revision loop in text detoxification and mathematical problem solving."
  - §4.3 Experiment 1: Fixed-State Identification: "At λhigh the evidence carries no information about the state"
  - §6.2 The Controller Keeps Responding to Verdicts That Carry No Information: "The gap did not fall when the verdicts stopped carrying information."
  - §6.2: "the controller’s acceptance rate on failing states rose from 0.707 under No-Verifier to 0.820 under A1"
- Bearing: direct precedent for Study 1's placebo (uninformative/shuffled checker verdicts) arm and for "the model
  follows verdicts regardless of content"; not finance, not numbers against filings. (a)–(d) none directly.

## 2608.19626 — Auditing and Decomposing Feedback-Driven Evolution in LLM Test Generation under the Oracle Problem
- First author Yunhao Liang (6 authors). v1 20 Aug 2026. **Full text read.**
- Code test generation; genuine 3-round feedback loop vs density-matched placebo, call- and slot-matched.
- Quotes:
  - §1 Introduction: "we introduce a density-matched placebo that preserves the iterative prompt, history size, detected-set cardinality, and kill-count density while randomizing the input–fault correspondence."
  - §3.3 Real and placebo feedback: "Real and Placebo are therefore matched in both calls and slots"
  - Abstract: "External Real-Placebo differences are +0.13 and -0.50 points, while held-out differences are +1.99 and +0.28 points and do not provide robust evidence of fine-grained feedback benefit."
- Bearing: second precedent for the placebo-feedback arm (with matched calls); code domain. (a)–(d) none.

## 2607.11414 — Confidently Wrong: Detecting Hallucinations in Financial Question Answering from LLM Internal States
- Single author Richard Zhe Wang. v1 13 Jul 2026, v2 13 Oct 2026 (v2 read). **Full text read.**
- Linear probes on residual stream; FinQA and TAT-QA; Qwen3-8B, Llama-3.1-8B, Gemma-2-9B.
- Quotes:
  - Abstract: "among confident answers, those for which all eight resamples agree, 15-23% are wrong on FinQA."
  - §6 Discussion and limitations: "The experiments are restricted to numerical answers, which can be graded mechanically, and the findings may not extend to free-text financial QA."
- Bearing: none of the four gaps. Supports the case against agreement as a correctness signal (vote arm). A trained
  probe could not serve as the study checker under AGENTS.md rule 11 (no trained part).

## 2610.04642 — Grounding Probes: Generator-Independent Hallucination Detection from Observer Model Hidden States
- First author Michael Rathmayr (3 authors, TU Wien / KR Labs). v1 3 Oct 2026. **Full text read.**
- Observer-model hidden-state probe for RAG grounding (RAGTruth); not numeric, not finance.
- Quotes:
  - §3 Grounding Probes: "We did not evaluate the released probes under quantization."
  - Abstract: "Fitted on 15,090 annotated responses it reaches 0.879-0.894 AUROC on RAGTruth test across four observers"
- Bearing: none of the four gaps.

## 2609.33052 — BudgetVerify: Budget-Tiered Verification for Financial QA
- First author Janet Jenq (2 authors). v1 27 Sep 2026. COLM 2026 Workshop on Efficient Reasoning. **Full text read.**
- Router chooses no verification / LLM check-and-revise / solve-first-then-compare (with deterministic calculator and
  operand grounding). FinQA only; gpt-5.4 family and Qwen 3.5/3.6 models; costs in tokens. Router is trained.
- Quotes:
  - §3.1 Problem Formulation: "We study financial question answering in a single-candidate generator-verifier setting."
  - §4 (baselines): "It is candidate-centered: it defaults to keeping the generator answer and revises only obvious local errors, such as malformed outputs, copied wrong values, or single-step arithmetic inconsistencies in the candidate’s stated operands."
- Bearing: (a) partial precedent for a cost-accounted check-and-revise arm in finance (QA, gold answers, not filings;
  verifier is the same LLM, not a deterministic XBRL checker; no training/serving factor). (b)(c)(d) none.

## SSRN 7415198 — point-in-time SEC data working paper
- **Not read.** papers.ssrn.com returned HTTP 403 with the page "Content Blocked ... We have detected that you may
  be using an automated script or search engine our site does not support." (both abstract page and Delivery.cfm).
  Title, author and content unknown. Not found on arXiv by searches (`point-in-time` AND `XBRL`/`EDGAR`,
  `restatement` AND `XBRL`, `"first-filed"`). Whether it counts verdict flips or evaluates LLMs **remains open**;
  the owner must open it in a browser.
- Adjacent arXiv items found by those searches (abstracts only): 2609.38754 "Reclassified to Conform" (Chris
  Martin, 30 Sep 2026; reconstructs multi-year statements across filings, "marked where a number was restated";
  no LLM evaluation, no flip count); 2608.12984 "Reconcile Once, Write Anytime" (Xing Zhang, 13 Aug 2026;
  point-in-time library + multi-agent report writer, "reading only evidence with as_of <= T (no look-ahead)",
  "A shared metric ledger removes 6,845 cross-section contradictions to zero"; deterministic QC gate; no restatement
  flip count stated in abstract). Neither fills (c) on abstract evidence; 2608.12984 is a further cousin of Study 1
  (written reports, as-of rule, contradictions) and was not read in full.

## ACL 2025.emnlp-main.479 — Does quantization affect models’ performance on long-context tasks?
- First author Anmol Mekala (UMass Amherst; with Atmakuru, Song, Karpinska, Iyyer). EMNLP 2025. **Full text read.**
- Five methods (FP8, GPTQ-int8, AWQ-int4, GPTQ-int4, BNB-nf4), five models, vLLM on A100/H100. Tasks: RULER and
  ONERULER (needle-in-a-haystack key-value retrieval, exact match), NoCha (claim pairs), FActScore (VeriScore
  factuality of biographies), CS4 (constrained story writing).
- Quotes:
  - §2 (benchmark tasks, RULER): "performance is measured using exact match accuracy against the gold answer."
  - App. B Benchmarks: additional details: "testing the model’s ability to precisely extract the correct value without partial matching."
  - §3 Results and discussion: "when model precision is reduced to 4-bits, regardless of the quantization method." (preceded by "accuracy on RULER and ONERULER drops by up to 16%")
- Bearing (b): it **does** measure exact retrieval of planted values (incl. 32-character UUIDs) from long synthetic
  contexts under quantisation, plus long-form factuality (VeriScore). It does **not** measure copying of numbers from
  filings/tool results into written prose, nor numeric contradiction against a source. So (b) stays "not found" for
  filed numbers in written analyses, but must be worded narrowly: exact-match retrieval under 4-bit is measured.

## ACL 2026.uncertainlp-main.37 — Does Quantization Change What Agreement Means? A Paired Audit of Homogeneous LLM Panels
- Single author Ananto Nayan Bala. UncertaiNLP 2026. **Full text read** (short paper).
- FP16 vs bitsandbytes NF4; Qwen2.5-3B, Phi-3.5-mini; 300 TruthfulQA MC1 + 300 GSM8K; five-member panels.
- Quotes:
  - Abstract: "Under strict parsing, quantization reduces GSM8K panel accuracy by 10.5 percentage points for Qwen2.5-3B and 6.3 for Phi-3.5-mini."
  - §3.1 Models, tasks, and generation: "Only the stored weights are converted after training; no retraining is performed, and prompts and decoding are unchanged."
  - §3.1: "GSM8K requests a derivation ending in FINAL: <number> within 256 new tokens."
- Bearing (b): task accuracy and agreement only; no copying or contradiction of source numbers. Bears on a
  serving x design interaction (vote under quantisation), not on (b) as defined.

---

## Updated gap verdicts

| Gap | Verdict after this pass | Change |
|---|---|---|
| (a) one measure across design, training and serving on many-number written analyses | **Not found** | 2612.13402 read: QA, cost in USD, no token match, no checker loop, no training/serving. But the *outcome* (contradicted claims in LLM-written memos vs filings) is anticipated by **2611.04375**; design-arm contrasts (token-matched self-review vs vote; placebo verdicts) are anticipated on other tasks by 2607.28576, 2612.19424, 2608.19626. |
| (b) wrong numbers under quantisation (exact copying of filed numbers) | **Not found**, wording narrowed | 2025.emnlp-main.479 measures exact-match retrieval of planted values under 4-bit (RULER), not filed numbers in prose; uncertainlp-37 accuracy/agreement only; FinVeriQA, 2607.28576, 2610.04642 name quantisation as an untested limitation. |
| (c) verdict flips first-filed vs restated | **Not found; SSRN 7415198 still unread** (403) | 2611.04375 mentions "later amendment" only as a limitation; 2609.38754 marks restated cells but evaluates no LLM. |
| (d) public sentence-number → concept/period/unit/scale set | unchanged (partly covered by HiFi-KPI, FiNER) | none of the papers read here releases such a set. |

## Verdict on "a study done in the same form"

No paper read is a study done in the same form as Study 1, 2 or 3 (same outcome — deterministic checking of
numbers against filings — and the same factors):
- **Study 1**: the nearest is 2611.04375 (same broad outcome on written memos, against official filings, 30
  companies), but its factor is four agent products, not analyst designs under a token cap; its checker is rule-based
  evidence matching, "not a test of XBRL tag identity"; it runs no feedback, placebo or by-reference arm. 2612.13402
  has design-like factors (single/vote/discussion/cascade) in finance but scores single QA answers against gold with no
  token matching and no checker loop. Together they mean Study 1 is a combination of known pieces (outcome from
  2611.04375; arms from 2607.28576, 2612.19424, 2608.19626, 2612.13402), not a new question; public text must cite them
  and should not claim first measurement of contradicted numbers in LLM-written financial analyses.
- **Study 2**: nothing here (gap d unchanged).
- **Study 3**: nothing here measures contradicted numbers or exact copying of filed numbers under quantisation or
  other serving choices; FinVeriQA serves 4-bit models on a T4 but does not vary serving.

AGENTS.md rule 14 ("Stop and ask when: T001 finds a study done in the same form") is, on this evidence, not
triggered; but 2611.04375 is close enough to Study 1's outcome that the owner should see it before Study 1's
pre-registration. SSRN 7415198 remains unread and is the one open item for gap (c).
