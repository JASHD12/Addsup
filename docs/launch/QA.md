# Ten likely questions

Draft answers by the coding agent, for the owner to rewrite in their own words. No answer
states a measured number: those come from `FACTS.md` with their record.

1. **Is this investment advice?** No. AddsUp says whether a number matches what the
   company filed. It never says buy, sell or hold, gives no price target and proposes no
   allocation; a test checks the repository's text for advice wording, and the refusal
   check measures the analyst on 50 requests for advice (`docs/REPORT.md`).

2. **Why not compare with the latest value?** Because the first reported value was true
   when it was written. After a restatement or a split both values are filed facts; the
   checker keeps both and says which one a text uses.

3. **Where do the facts come from?** The SEC's XBRL company facts, the companies' own
   tagged numbers, with the filing and acceptance time of each version. Official data
   only; no scraped prices, no third-party fundamentals.

4. **How do you know the checker is right?** Four checks, each with an interval: seeded
   errors with known answers, an independent referee written from the design only,
   outside answer sets, and labels by the owner on a sample. See `FACTS.md` for the
   numbers once they exist.

5. **What about look-ahead in back-tests?** Every query carries an as-of time and a
   filing becomes visible at its acceptance time. A property test checks that nothing
   accepted later is ever returned.

6. **Which LLMs did you test?** Open-weight models on a free GPU, chosen by a rule
   registered before the run; the exact model and revision are in each record and in the
   report.

7. **Does a cleverer agent design fix wrong numbers?** That is Study 1's question, with
   nine designs at one token cap. The answer is in the report with intervals, including if
   it is "no difference".

8. **Can I use it in my own agent?** Yes: `pip install addsup`, the MCP server
   (`addsup mcp`), the HTTP API, the GitHub Action or the agent skill. All read-only.

9. **What does it not cover?** US filers with XBRL data, the ten metrics and three derived
   values in `docs/DESIGN.md`, and numbers a sentence binds to a company and a period.
   Segment figures, guidance and non-GAAP measures are not checked; they come back as not
   checkable.

10. **Who built it?** The owner set the questions and decisions; a coding agent wrote the
    code under the rules in `AGENTS.md`. `docs/HOW_THIS_WAS_BUILT.md` says exactly who did
    what.
