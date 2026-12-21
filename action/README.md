# AddsUp GitHub Action

Checks the company figures written in Markdown files against what the companies filed
with the SEC, from a snapshot pinned in your repository. It writes a job summary with every
verdict and its filing, and marks each contradicted number at its line. It never fetches
from the SEC during the build and never gives investment advice.

```yaml
- uses: actions/checkout@v7
- uses: JASHD12/Addsup/action@main
  with:
    files: "reports/**/*.md"
    snapshot: data/snapshot        # from scripts/snapshot.py; "demo" = invented companies
    fail-on: contradicted          # never | contradicted | not-checkable
```

A file can name its default company and period:

```markdown
<!-- addsup: company=EXMP period=FY2024 as-of=2025-06-30 -->
```

Numbers inside code blocks and comments are not read.
