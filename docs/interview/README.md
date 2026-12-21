# Interview material (T409)

Written by the coding agent as study material for the owner (H6, H12). It is not the
owner's own text: the answers in an interview are the owner's, in their own words, after
working through what is here. `docs/HOW_THIS_WAS_BUILT.md` says who did what.

- `WALKTHROUGH.md`: the four core files of the checker, read in order: `claims.py`,
  `tolerance.py`, `resolve.py`, `match.py`. The goal (pack, "Measures"): explain
  `match.py` at a whiteboard in ten minutes.
- `WHITEBOARD.md`: what to draw, in what order, and the three questions that usually
  follow.
- `drills/`: five repair drills. Each plants one fault (as-of leak, tolerance, fiscal
  year, basis, token cap) that at least one test catches. The goal: find and repair a
  planted fault in 45 minutes.

```bash
uv run python -m scripts.drill list
uv run python -m scripts.drill start 1
```

Do a drill on a throwaway branch, with the patch file closed: the patch names the fault.
`tests/test_drills.py` keeps every drill working as the code changes.

The owner's part, not written here: the three hardest cases in your own words (H6), and
the pitch said aloud to one person (H12).
