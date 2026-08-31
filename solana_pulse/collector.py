from __future__ import annotations

import math
import statistics
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .http import FetchError, HttpClient, utc_now

LAMPORTS_PER_SOL = 1_000_000_000
RPC_URL = "https://api.mainnet-beta.solana.com"
CHAINS_URL = "https://api.llama.fi/v2/chains"
DEX_URL = "https://api.llama.fi/overview/dexs/Solana?excludeTotalDataChart=false&excludeTotalDataChartBreakdown=true&dataType=dailyVolume"
FEES_URL = "https://api.llama.fi/overview/fees/Solana?excludeTotalDataChart=false&excludeTotalDataChartBreakdown=true&dataType=dailyFees"
REVENUE_URL = "https://api.llama.fi/overview/fees/Solana?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true&dataType=dailyRevenue"
STABLECOINS_URL = "https://stablecoins.llama.fi/stablecoinchains"
COINGECKO_URL = "https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd&include_24hr_change=true&include_market_cap=true&include_last_updated_at=true"
NEWS_URL = "https://solana.com/news/rss.xml"
SIMD_RAW = "https://raw.githubusercontent.com/solana-foundation/solana-improvement-documents/main/"

SIMD_PATHS = (
    "proposals/0326-alpenglow.md",
    "proposals/0384-alpenglow-migration.md",
    "proposals/0525-reduce-slot-times.md",
)


def _safe(call: Callable[[], Any], default: Any = None) -> Any:
    try:
        return call()
    except (FetchError, KeyError, TypeError, ValueError, ET.ParseError):
        return default


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _sol(value: Any) -> float | None:
    number = _as_number(value)
    return number / LAMPORTS_PER_SOL if number is not None else None


def _iso_timestamp(value: Any) -> str | None:
    number = _as_number(value)
    if number is None:
        return None
    return datetime.fromtimestamp(number, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _history(rows: Any, limit: int = 30) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        return []
    result: list[dict[str, Any]] = []
    for item in rows[-limit:]:
        if not isinstance(item, list) or len(item) < 2:
            continue
        timestamp, value = _as_number(item[0]), _as_number(item[1])
        if timestamp is None or value is None:
            continue
        result.append({"observed_at": _iso_timestamp(timestamp), "value": value})
    return result


def _frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    result: dict[str, str] = {}
    for line in text.splitlines()[1:]:
        if line.strip() == "---":
            break
        if ":" not in line or line.startswith((" ", "\t")):
            continue
        key, value = line.split(":", 1)
        result[key.strip()] = value.strip().strip("'\"")
    return result


def _performance_rows(samples: Any, generated_at: str) -> list[dict[str, Any]]:
    if not isinstance(samples, list):
        return []
    cursor = datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
    result: list[dict[str, Any]] = []
    for sample in samples:
        if not isinstance(sample, dict):
            continue
        seconds = _as_number(sample.get("samplePeriodSecs"))
        slots = _as_number(sample.get("numSlots"))
        transactions = _as_number(sample.get("numTransactions"))
        non_vote = _as_number(sample.get("numNonVoteTransactions"))
        if not seconds or seconds <= 0 or transactions is None:
            continue
        cursor -= timedelta(seconds=seconds)
        result.append(
            {
                "observed_at": cursor.isoformat(timespec="seconds").replace("+00:00", "Z"),
                "slot": int(sample.get("slot", 0)),
                "sample_seconds": seconds,
                "tps": transactions / seconds,
                "non_vote_tps": non_vote / seconds if non_vote is not None else None,
                "slot_time_ms": (seconds / slots * 1000) if slots else None,
            }
        )
    return list(reversed(result))


def _rpc(client: HttpClient, max_samples: int) -> dict[str, Any]:
    requests = [
        ("health", "getHealth", []),
        ("epoch", "getEpochInfo", [{"commitment": "finalized"}]),
        ("performance", "getRecentPerformanceSamples", [max_samples]),
        ("votes", "getVoteAccounts", [{"commitment": "finalized"}]),
        ("supply", "getSupply", [{"commitment": "finalized", "excludeNonCirculatingAccountsList": True}]),
        ("priority_fees", "getRecentPrioritizationFees", []),
    ]
    payload = [
        {"jsonrpc": "2.0", "id": source_id, "method": method, "params": params}
        for source_id, method, params in requests
    ]
    raw = client.json("solana_rpc", "Solana mainnet JSON-RPC batch", RPC_URL, payload=payload)
    if not isinstance(raw, list):
        raise FetchError("Solana batch response was not an array")
    mapped = {str(item.get("id")): item for item in raw if isinstance(item, dict)}
    results: dict[str, Any] = {}
    batch_errors: list[str] = []
    for source_id, _, _ in requests:
        item = mapped.get(source_id, {})
        error = item.get("error") if item else {"message": "missing response"}
        if error:
            message = error.get("message") if isinstance(error, dict) else str(error)
            batch_errors.append(f"{source_id}: {message}")
            results[source_id] = None
        else:
            results[source_id] = item.get("result")
    if batch_errors:
        observation = next((item for item in reversed(client.observations) if item.id == "solana_rpc"), None)
        if observation is not None:
            observation.status = "error"
            observation.error = ("partial batch failure: " + "; ".join(batch_errors))[:240]
    return results


def _rss(text: str, limit: int = 6) -> list[dict[str, Any]]:
    root = ET.fromstring(text)
    result: list[dict[str, Any]] = []
    for item in root.findall("./channel/item")[:limit]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        published = (item.findtext("pubDate") or "").strip()
        if title and link.startswith("https://"):
            result.append({"title": title, "url": link, "published_at": published})
    return result


def _robust_score(value: float, population: list[float]) -> float:
    if len(population) < 5:
        return 0.0
    median = statistics.median(population)
    deviations = [abs(item - median) for item in population]
    mad = statistics.median(deviations)
    if mad == 0:
        return 0.0
    return 0.6745 * (value - median) / mad


def detect_anomalies(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    anomalies: list[dict[str, Any]] = []
    performance = snapshot.get("performance", [])
    tps_values = [row["tps"] for row in performance if _as_number(row.get("tps")) is not None]
    for row in performance[-12:]:
        tps = _as_number(row.get("tps"))
        if tps is None:
            continue
        score = _robust_score(tps, tps_values)
        if abs(score) >= 3.5:
            anomalies.append(
                {
                    "severity": "warning",
                    "metric": "tps",
                    "observed_at": row["observed_at"],
                    "value": tps,
                    "rule": "absolute robust z-score >= 3.5 against the collected window",
                    "score": score,
                }
            )

    network = snapshot.get("network", {})
    delinquent = _as_number(network.get("delinquent_validator_count")) or 0
    total_validators = _as_number(network.get("validator_count")) or 0
    if total_validators and delinquent / total_validators >= 0.02:
        anomalies.append(
            {
                "severity": "warning",
                "metric": "delinquent_validator_share",
                "value": delinquent / total_validators,
                "rule": "delinquent validators >= 2% of observed vote accounts",
            }
        )

    slot_time = _as_number(network.get("slot_time_ms"))
    if slot_time is not None and slot_time > 550:
        anomalies.append(
            {
                "severity": "warning",
                "metric": "slot_time_ms",
                "value": slot_time,
                "rule": "latest sample slot time > 550 ms",
            }
        )

    economics = snapshot.get("economics", {})
    price_change = _as_number(economics.get("sol_price_change_24h_pct"))
    if price_change is not None and abs(price_change) >= 8:
        anomalies.append(
            {
                "severity": "notice",
                "metric": "sol_price_change_24h_pct",
                "value": price_change,
                "rule": "absolute 24-hour SOL price change >= 8%",
            }
        )
    dex_change = _as_number(economics.get("dex_volume_change_1d_pct"))
    if dex_change is not None and abs(dex_change) >= 20:
        anomalies.append(
            {
                "severity": "notice",
                "metric": "dex_volume_change_1d_pct",
                "value": dex_change,
                "rule": "absolute day-over-day DEX volume change >= 20%",
            }
        )

    for source in snapshot.get("sources", []):
        if source.get("status") == "error":
            anomalies.append(
                {
                    "severity": "data_gap",
                    "metric": source.get("id", "source"),
                    "value": None,
                    "rule": "source fetch failed; affected metrics are unavailable, not carried forward",
                }
            )
    return anomalies


def collect(client: HttpClient | None = None, max_samples: int = 60) -> dict[str, Any]:
    client = client or HttpClient()
    generated_at = utc_now()
    rpc = _safe(lambda: _rpc(client, max_samples), {})
    epoch = rpc.get("epoch") if isinstance(rpc, dict) else None
    votes = rpc.get("votes") if isinstance(rpc, dict) else None
    supply = rpc.get("supply") if isinstance(rpc, dict) else None
    fees = rpc.get("priority_fees") if isinstance(rpc, dict) else None
    performance = _performance_rows(rpc.get("performance"), generated_at) if isinstance(rpc, dict) else []

    current_validators = votes.get("current", []) if isinstance(votes, dict) else []
    delinquent_validators = votes.get("delinquent", []) if isinstance(votes, dict) else []
    all_validators = [item for item in current_validators + delinquent_validators if isinstance(item, dict)]
    top_validators = sorted(all_validators, key=lambda item: item.get("activatedStake", 0), reverse=True)[:15]
    activated_stake = sum(item.get("activatedStake", 0) for item in current_validators if isinstance(item.get("activatedStake"), int))
    delinquent_stake = sum(item.get("activatedStake", 0) for item in delinquent_validators if isinstance(item.get("activatedStake"), int))

    fee_values = [item.get("prioritizationFee") for item in fees or [] if isinstance(item, dict) and isinstance(item.get("prioritizationFee"), int)]
    positive_fees = [value for value in fee_values if value > 0]
    latest_perf = performance[-1] if performance else {}
    supply_value = supply.get("value", {}) if isinstance(supply, dict) else {}

    network = {
        "health": rpc.get("health") if isinstance(rpc, dict) else None,
        "absolute_slot": epoch.get("absoluteSlot") if isinstance(epoch, dict) else None,
        "block_height": epoch.get("blockHeight") if isinstance(epoch, dict) else None,
        "epoch": epoch.get("epoch") if isinstance(epoch, dict) else None,
        "epoch_progress_pct": (
            epoch.get("slotIndex", 0) / epoch.get("slotsInEpoch", 1) * 100
            if isinstance(epoch, dict) and epoch.get("slotsInEpoch")
            else None
        ),
        "transaction_count": epoch.get("transactionCount") if isinstance(epoch, dict) else None,
        "tps": latest_perf.get("tps"),
        "non_vote_tps": latest_perf.get("non_vote_tps"),
        "slot_time_ms": latest_perf.get("slot_time_ms"),
        "validator_count": len(all_validators) if votes else None,
        "active_validator_count": len(current_validators) if votes else None,
        "delinquent_validator_count": len(delinquent_validators) if votes else None,
        "active_stake_sol": _sol(activated_stake),
        "delinquent_stake_sol": _sol(delinquent_stake),
        "total_supply_sol": _sol(supply_value.get("total")),
        "circulating_supply_sol": _sol(supply_value.get("circulating")),
        "median_priority_fee_micro_lamports_per_cu": statistics.median(fee_values) if fee_values else None,
        "median_nonzero_priority_fee_micro_lamports_per_cu": statistics.median(positive_fees) if positive_fees else None,
    }

    chains = _safe(lambda: client.json("defillama_tvl", "DeFiLlama chain TVL", CHAINS_URL), [])
    solana_chain = next((item for item in chains if isinstance(item, dict) and item.get("name") == "Solana"), {})
    dex = _safe(lambda: client.json("defillama_dex", "DeFiLlama Solana DEX volume", DEX_URL), {})
    fee_data = _safe(lambda: client.json("defillama_fees", "DeFiLlama Solana fees", FEES_URL), {})
    revenue = _safe(lambda: client.json("defillama_revenue", "DeFiLlama Solana protocol revenue", REVENUE_URL), {})
    stablecoins = _safe(lambda: client.json("defillama_stablecoins", "DeFiLlama stablecoin chains", STABLECOINS_URL), [])
    solana_stables = next((item for item in stablecoins if isinstance(item, dict) and item.get("name") == "Solana"), {})
    coin = _safe(lambda: client.json("coingecko_sol", "CoinGecko SOL market data", COINGECKO_URL), {})
    sol_market = coin.get("solana", {}) if isinstance(coin, dict) else {}

    economics = {
        "sol_price_usd": _as_number(sol_market.get("usd")),
        "sol_price_change_24h_pct": _as_number(sol_market.get("usd_24h_change")),
        "sol_market_cap_usd": _as_number(sol_market.get("usd_market_cap")),
        "sol_price_updated_at": _iso_timestamp(sol_market.get("last_updated_at")),
        "tvl_usd": _as_number(solana_chain.get("tvl")),
        "dex_volume_24h_usd": _as_number(dex.get("total24h")) if isinstance(dex, dict) else None,
        "dex_volume_change_1d_pct": _as_number(dex.get("change_1d")) if isinstance(dex, dict) else None,
        "fees_24h_usd": _as_number(fee_data.get("total24h")) if isinstance(fee_data, dict) else None,
        "protocol_revenue_24h_usd": _as_number(revenue.get("total24h")) if isinstance(revenue, dict) else None,
        "stablecoin_supply_usd": _as_number((solana_stables.get("totalCirculatingUSD") or {}).get("peggedUSD")),
    }

    news_text = _safe(lambda: client.text("solana_news", "Solana official news RSS", NEWS_URL), "")
    news = _safe(lambda: _rss(news_text), []) if news_text else []

    upgrades: list[dict[str, Any]] = []
    for path in SIMD_PATHS:
        url = SIMD_RAW + path
        text = _safe(lambda p=path, u=url: client.text(f"simd_{p.split('/')[-1][:4]}", f"Solana SIMD {p}", u), "")
        metadata = _frontmatter(text) if text else {}
        if metadata:
            upgrades.append(
                {
                    "simd": metadata.get("simd"),
                    "title": metadata.get("title"),
                    "status": metadata.get("status"),
                    "created": metadata.get("created"),
                    "url": "https://github.com/solana-foundation/solana-improvement-documents/blob/main/" + path,
                }
            )

    snapshot: dict[str, Any] = {
        "schema_version": 1,
        "generated_at": generated_at,
        "network_name": "Solana mainnet-beta",
        "status": "ready",
        "network": network,
        "economics": economics,
        "performance": performance,
        "dex_volume_history": _history(dex.get("totalDataChart") if isinstance(dex, dict) else []),
        "fees_history": _history(fee_data.get("totalDataChart") if isinstance(fee_data, dict) else []),
        "validators": [
            {
                "node_pubkey": item.get("nodePubkey"),
                "vote_pubkey": item.get("votePubkey"),
                "activated_stake_sol": _sol(item.get("activatedStake")),
                "commission_pct": _as_number(item.get("commission")),
                "delinquent": item in delinquent_validators,
            }
            for item in top_validators
        ],
        "news": news,
        "upgrades": upgrades,
        "coverage": {
            "included": [
                "network performance and epoch progress",
                "validator activity, stake, commission, and delinquency",
                "SOL price and market capitalization",
                "TVL, DEX volume, fees, protocol revenue, and stablecoin supply",
                "official ecosystem news and SIMD upgrade status",
                "bounded robust anomaly detection and source health",
            ],
            "not_included": [
                "daily active addresses require an indexed address dataset",
                "true Real Economic Value requires MEV/tip data and is not equated with protocol revenue",
                "tokenized-equity volume is omitted until an authoritative no-key source is available",
                "social sentiment is omitted because X access requires credentials and terms-sensitive collection",
            ],
        },
        "methodology": {
            "anomaly_model": "Median absolute deviation with |robust z| >= 3.5 plus explicit operational thresholds.",
            "freshness_policy": "No last-known-good values are silently carried forward; failed source values become null.",
            "units": "SOL values are converted from lamports. DeFiLlama and CoinGecko monetary values are nominal USD.",
        },
    }
    snapshot["sources"] = [item.to_dict() for item in client.observations]
    snapshot["status"] = "partial" if any(item["status"] != "ok" for item in snapshot["sources"]) else "ready"
    snapshot["anomalies"] = detect_anomalies(snapshot)
    return snapshot
