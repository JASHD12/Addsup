---
title: AddsUp
emoji: 🧮
colorFrom: gray
colorTo: green
sdk: docker
app_port: 7860
license: mit
short_description: Checks numbers about US companies against their SEC filings
---

# AddsUp

Paste a text about a US listed company; every number in it is checked against what the
company filed with the SEC (XBRL company facts). Each number comes back verified,
contradicted or not checkable, with the filed fact and a link to its filing.

- API: `/api/verify/text`, `/api/verify/claims`, `/api/history`, `/api/facts`,
  `/api/companies`, `/api/health` (OpenAPI at `/docs`).
- MCP (stateless Streamable HTTP): `/mcp/`.
- Nothing you paste is stored or logged.
- AddsUp gives no investment advice: no buy, sell or hold, no price targets.

Code and method: https://github.com/JASHD12/Addsup
