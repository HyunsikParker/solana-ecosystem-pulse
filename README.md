# Solana Ecosystem Pulse

Solana Ecosystem Pulse is a dependency-free, automatically refreshed report on Solana mainnet health and ecosystem activity. One command collects public data and produces three consistent outputs:

- an interactive, accessible HTML dashboard;
- a human-readable Markdown report;
- machine-readable, schema-versioned JSON.

**Live dashboard:** <https://hyunsikparker.github.io/solana-ecosystem-pulse/>

**Current JSON:** <https://hyunsikparker.github.io/solana-ecosystem-pulse/data/latest.json>

**Current Markdown:** <https://hyunsikparker.github.io/solana-ecosystem-pulse/report.md>

No API keys, wallet connection, external Python packages, JavaScript libraries, remote fonts, or analytics are required.

## Run it

Python 3.11 or later is required.

```bash
python -m solana_pulse --output-dir public
python -m http.server 8000 --directory public
```

Open <http://localhost:8000>. The command prints a compact generation receipt and exits non-zero only when the core Solana slot is unavailable.

Run the test suite:

```bash
python -m unittest discover -s tests -v
```

## What it measures

| Area | Measurements | Controlling source |
|---|---|---|
| Network | health, slot, block height, epoch progress, total and non-vote TPS, slot time | Solana JSON-RPC |
| Validators | current/delinquent counts, activated stake, commission, leading vote accounts | Solana JSON-RPC |
| Supply and fees | total/circulating SOL, recent priority fees in micro-lamports per compute unit | Solana JSON-RPC |
| Markets | SOL price, 24-hour movement, market capitalization | CoinGecko |
| DeFi economy | TVL, DEX volume, stablecoin supply, fees, protocol revenue | DeFiLlama |
| Development | Alpenglow, migration, reduced-slot-time proposal status | Official SIMD repository |
| Community | recent official ecosystem news | Solana RSS |
| Trust | per-source URL, timestamp, latency, error state, explicit coverage gaps | generation receipt |

The dashboard exposes source freshness beside the data rather than hiding it in build logs. A failed source produces a visible `partial` snapshot and `null` values; a previous observation is never silently presented as current.

## Automation

The [refresh workflow](.github/workflows/refresh.yml) runs every six hours and on demand. It executes the tests, collects a fresh snapshot, regenerates all three formats, and publishes the `public/` directory to GitHub Pages. It needs no repository secrets.

To enable the hosted version on a fork, set **Settings → Pages → Source** to **GitHub Actions** and run the workflow once.

## Anomaly detection

TPS anomalies use a robust median-absolute-deviation score over the bounded collection window. Explicit operational thresholds cover slot time, validator delinquency, SOL price movement, DEX-volume movement, and source failure. Each alert includes its rule, value, and observation time; no opaque anomaly score is treated as a fact.

See [Methodology](docs/METHODOLOGY.md) for definitions, thresholds, and deliberate non-equivalences. See [Architecture](docs/ARCHITECTURE.md) for the update path and [Security](SECURITY.md) for the data boundary.

## Output contract

`public/data/latest.json` contains:

- `schema_version`, `generated_at`, `network_name`, and snapshot `status`;
- normalized `network` and `economics` metrics;
- bounded performance, DEX-volume, fee, and validator rows;
- official news and upgrade-watch entries;
- anomaly records, source receipts, coverage limits, and methodology.

The Markdown and HTML renderers consume that same in-memory object, preventing metric drift across formats.

## Design decisions

The interface is a compact operational surface, not a marketing page. It uses local fonts, high-contrast semantic tokens, keyboard-visible controls, 44-pixel touch targets, reduced-motion support, responsive one-column fallbacks, SVG charts with focusable points, and adjacent data tables. No meaning relies on color alone.

## Known coverage gaps

- Daily active addresses require a trustworthy indexed address dataset.
- Protocol revenue is not presented as true Real Economic Value; authoritative MEV/tip coverage is required for that claim.
- Tokenized-equity volume is withheld until a stable authoritative no-key source is identified.
- X sentiment is omitted because a stable, credentials-free, terms-compatible source is unavailable.

These gaps are also visible inside every generated report so a partial measurement surface cannot be mistaken for comprehensive ground truth.

## License

MIT
