# The whiteboard version (ten minutes)

Draw left to right:

1. **Text** -> `extract` (rules, or a model with a JSON schema) -> **claims**: company,
   metric, period, value as written, scale, unit, basis wanted.
2. **Snapshot** of SEC XBRL company facts, every version of every fact with its filing
   and acceptance time. Draw a time axis: versions appear at acceptance times; the as-of
   line cuts it.
3. **Resolver**: metric + period -> histories -> an expression -> candidates replayed over
   time: first reported ... restated, plus mixed.
4. **Tolerance** box: half a unit of the last significant written digit.
5. **Decision** (`match.py`): verified / contradicted (wrong basis, mixed basis, value of
   another fact, mismatch) / not checkable. Arrow to the **report**, which links every
   verdict to its filing.

Then one line under it: the same checker scores the studies (no trained part), serves the
API, MCP server, Action and environment.

Questions that usually follow:

- "Why not just compare with the latest value?" A text written before a restatement was
  right when written. Both values are true; the checker says which one a text uses.
- "How do you know the checker is right?" Seeded errors with a known answer, an
  independent referee written from the design only, outside answer sets, and the owner's
  own labels, each with an interval (`docs/REPORT.md`, instrument checks).
- "What stops look-ahead?" Every query carries an as-of time; rows become visible at
  their acceptance time; a property test checks that nothing after it is returned.
