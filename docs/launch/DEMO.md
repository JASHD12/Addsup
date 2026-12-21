# 90-second demo

Screen recording at phone width, then a terminal. Times are cumulative. Numbers spoken in
the demo are read off the screen, not from this script: they come from the snapshot shown.

**0:00 to 0:15. The problem.** Open the site. The first screen shows one figure with two
values, both filed by the company: as first reported, and after a restatement or a split.
Say: "Both are true. An LLM that writes one of them is right or wrong depending on which
one it meant. AddsUp checks which."

**0:15 to 0:40. Check a text.** Paste a short paragraph an LLM wrote about the company
into the box and press Check. Each number gets a verdict: verified, contradicted, or not
checkable, with the filing it was checked against. Tap one filing link: it opens the SEC
filing index.

**0:40 to 0:55. The history.** Open the company's facts. Each figure lists every filed
version with its form, accession number and date. Point at a restated one.

**0:55 to 1:15. For developers.** Terminal:

```bash
uvx addsup history <TICKER> eps_diluted FY2024
uvx addsup verify --file answer.md --company <TICKER>
```

Then one line on the MCP server ("five read-only tools; an agent checks its own numbers
before it answers") and the GitHub Action.

**1:15 to 1:30. The studies.** Open the studies section: the three questions, each
registered before it ran, each result with its interval and its record. End on: "It never
says buy or sell. It says whether the number is the one the company filed."
