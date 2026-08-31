# Architecture

```text
Solana RPC ─────────────┐
DeFiLlama APIs ─────────┤
CoinGecko API ──────────┼─> collector.py ─> versioned snapshot
Solana RSS ─────────────┤                         │
Official SIMD documents┘                         ├─> data/latest.json
                                                  ├─> report.md
                                                  └─> index.html
                                                         │
GitHub Actions (6-hour schedule) ────────────────────────┴─> GitHub Pages
```

The collector and renderers use only the Python standard library. The generated HTML embeds the exact snapshot, provides interactive filters and SVG charts, and remains readable through adjacent tables. GitHub Pages hosts immutable output from each successful workflow run; the next run replaces it with a fresh snapshot.

Partial-source behavior is intentional. One failed enrichment endpoint does not erase healthy network observations or prevent publication, while a missing core Solana slot makes the command exit non-zero.
