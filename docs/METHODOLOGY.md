# Methodology

## Measurement object

Solana Pulse measures the observable state of Solana mainnet and selected ecosystem-level economic activity at one collection time. It is an operational snapshot, not investment advice and not a historical ledger.

## Source hierarchy

1. Solana JSON-RPC controls network, epoch, supply, performance, priority-fee (micro-lamports per compute unit), and validator observations.
2. Official Solana RSS and the Solana Improvement Documents repository control news and upgrade status.
3. DeFiLlama supplies TVL, DEX volume, stablecoin supply, fees, and protocol revenue.
4. CoinGecko supplies SOL price and market capitalization.

Every request produces a source-health record with URL, fetch time, latency, state, and a bounded error message. A failed source becomes unavailable; the collector never substitutes a previous value without saying so.

## Derived metrics

- TPS = `numTransactions / samplePeriodSecs`.
- Non-vote TPS = `numNonVoteTransactions / samplePeriodSecs`.
- Slot time = `samplePeriodSecs / numSlots × 1000` milliseconds.
- Epoch progress = `slotIndex / slotsInEpoch × 100`.
- Stake and supply values convert lamports to SOL at `1 SOL = 1,000,000,000 lamports`.
- Delinquent validator share uses the count of current plus delinquent vote accounts returned by the same RPC response.
- The DEX headline is DeFiLlama's rolling 24-hour total; the chart uses its UTC calendar-day series, so the two are not expected to be identical.

## Anomaly rules

Recent TPS is compared with the entire collected performance window using the median absolute deviation. A sample is marked when its absolute robust z-score is at least 3.5. Operational rules additionally flag:

- delinquent validator share at or above 2%;
- latest average slot time above 550 ms;
- absolute 24-hour SOL price change at or above 8%;
- absolute day-over-day DEX volume change at or above 20%;
- any failed data source.

These are transparent attention rules, not forecasts. No threshold is tuned on the final holdout snapshot.

## Important non-equivalences

DeFiLlama protocol revenue is not labelled Real Economic Value because true REV also needs authoritative MEV/tip coverage. Daily active addresses and tokenized-equity volume need indexed sources that are not available through the selected no-key source set. Social sentiment is omitted instead of scraping X without credentials or stable data rights.
