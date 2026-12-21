# AddsUp

AddsUp (package and command `addsup`) checks every number that an LLM writes about a
listed company against what the company filed, and shows the source of each number.

A figure can have two true values: as first reported, and as restated in a later filing
(a share split, a corrected error, a reclassification). AddsUp keeps both and says which
one a text uses. The checker works on any text and will be offered as a Python package, an
HTTP API, an MCP server, a GitHub Action and an environment for training.

The same checker is the measuring instrument of three studies, each registered before it
runs. They ask one question from three sides: what is the cheapest way to make an LLM
analyst stop stating wrong numbers? Design (nine ways of building the analyst at one token
cap), training (a small model that links a number in a sentence to its filed fact) and
serving (quantisation, caching, constrained output and capacity on a free GPU).

AddsUp is not an adviser. It never says buy, sell or hold, never gives a price target and
never proposes an allocation. It measures whether numbers are right, not whether a trade
pays. Version 1 covers US filers and uses the SEC's official XBRL data.

## Status

Work started on 21 December 2026. Nothing is released yet, and no study has run. Every
number this repository will publish comes from a recorded run under `study/records/` and
names it.

- Plan and rules for contributors and coding agents: `AGENTS.md`
- Design: `docs/DESIGN.md`
- Task list: `TASKS.md`; items waiting for the owner: `HUMAN_TODO.md`
- Related work: `docs/RELATED_WORK.md`

## Development

```bash
uv sync
uv run pytest
```

## Licence

MIT. Third-party code and data: `THIRD_PARTY.md`.
