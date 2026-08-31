# Security and data handling

Solana Pulse reads public HTTPS endpoints and writes public aggregate network data. It does not request wallet keys, API keys, cookies, or personal data.

## Boundaries

- HTTP requests have bounded timeouts and retries.
- Remote values are parsed as data and escaped before embedding in HTML.
- Failed values become `null`; stale values are not silently carried forward.
- The generated site has no third-party scripts, remote fonts, trackers, forms, or wallet connection.
- GitHub Actions receives only the default short-lived permissions needed to publish Pages.

Report a security concern through the repository's private security-advisory feature. Do not include secrets in a public issue.
