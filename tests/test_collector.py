from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from solana_pulse.collector import collect, detect_anomalies
from solana_pulse.http import FetchError, SourceObservation, utc_now
from solana_pulse.render import render_markdown, write_outputs


class FakeClient:
    def __init__(self, fail: set[str] | None = None) -> None:
        self.fail = fail or set()
        self.observations: list[SourceObservation] = []

    def _record(self, source_id: str, url: str, status: str = "ok") -> None:
        self.observations.append(
            SourceObservation(source_id, source_id.replace("_", " "), url, utc_now(), status, 3, "fixture failure" if status == "error" else None)
        )

    def json(self, source_id: str, label: str, url: str, *, payload=None):
        if source_id in self.fail:
            self._record(source_id, url, "error")
            raise FetchError("fixture failure")
        self._record(source_id, url)
        if source_id == "solana_rpc":
            values = {
                "health": "ok",
                "epoch": {"absoluteSlot": 1000, "blockHeight": 900, "epoch": 8, "slotIndex": 50, "slotsInEpoch": 100, "transactionCount": 123456},
                "performance": [
                    {"slot": 1000 - index, "samplePeriodSecs": 60, "numSlots": 150, "numTransactions": 240000 + index * 100, "numNonVoteTransactions": 60000 + index * 50}
                    for index in range(12)
                ],
                "votes": {
                    "current": [
                        {"nodePubkey": "node-a", "votePubkey": "vote-a", "activatedStake": 2_000_000_000, "commission": 5},
                        {"nodePubkey": "node-b", "votePubkey": "vote-b", "activatedStake": 1_000_000_000, "commission": 7},
                    ],
                    "delinquent": [],
                },
                "supply": {"value": {"total": 600_000_000_000_000_000, "circulating": 500_000_000_000_000_000}},
                "priority_fees": [{"slot": 1000, "prioritizationFee": 0}, {"slot": 999, "prioritizationFee": 100}],
            }
            return [{"jsonrpc": "2.0", "id": key, "result": value} for key, value in values.items()]
        if source_id == "defillama_tvl":
            return [{"name": "Solana", "tvl": 9_500_000_000}]
        if source_id == "defillama_dex":
            return {"total24h": 2_000_000_000, "change_1d": 5.5, "totalDataChart": [[1700000000 + day * 86400, 1_000_000_000 + day * 10_000_000] for day in range(30)]}
        if source_id == "defillama_fees":
            return {"total24h": 10_000_000, "totalDataChart": [[1700000000, 9_000_000], [1700086400, 10_000_000]]}
        if source_id == "defillama_revenue":
            return {"total24h": 5_000_000}
        if source_id == "defillama_stablecoins":
            return [{"name": "Solana", "totalCirculatingUSD": {"peggedUSD": 15_000_000_000}}]
        if source_id == "coingecko_sol":
            return {"solana": {"usd": 100, "usd_24h_change": 2.5, "usd_market_cap": 60_000_000_000, "last_updated_at": 1700000000}}
        raise AssertionError(source_id)

    def text(self, source_id: str, label: str, url: str) -> str:
        if source_id in self.fail:
            self._record(source_id, url, "error")
            raise FetchError("fixture failure")
        self._record(source_id, url)
        if source_id == "solana_news":
            return """<?xml version='1.0'?><rss><channel><item><title>Network update</title><link>https://solana.com/news/update</link><pubDate>Sun, 30 Aug 2026 00:00:00 GMT</pubDate></item></channel></rss>"""
        return """---
simd: '0525'
title: Reduce Slot Times
status: Draft
created: 2026-05-01
---
Summary
"""


class PartialRpcClient(FakeClient):
    def json(self, source_id: str, label: str, url: str, *, payload=None):
        result = super().json(source_id, label, url, payload=payload)
        if source_id == "solana_rpc":
            result = [dict(item) for item in result]
            supply = next(item for item in result if item["id"] == "supply")
            supply.pop("result")
            supply["error"] = {"code": -32000, "message": "fixture RPC method failure"}
        return result


class CollectorTests(unittest.TestCase):
    def test_collects_and_derives_a_ready_snapshot(self) -> None:
        snapshot = collect(FakeClient(), max_samples=12)
        self.assertEqual(snapshot["status"], "ready")
        self.assertEqual(snapshot["network"]["health"], "ok")
        self.assertAlmostEqual(snapshot["network"]["tps"], 4000.0)
        self.assertAlmostEqual(snapshot["network"]["slot_time_ms"], 400.0)
        self.assertEqual(snapshot["network"]["active_validator_count"], 2)
        self.assertEqual(snapshot["economics"]["tvl_usd"], 9_500_000_000)
        self.assertEqual(len(snapshot["dex_volume_history"]), 30)
        self.assertEqual(len(snapshot["upgrades"]), 3)
        self.assertGreaterEqual(len(snapshot["sources"]), 10)

    def test_source_failure_is_visible_and_never_backfilled(self) -> None:
        snapshot = collect(FakeClient({"coingecko_sol"}), max_samples=12)
        self.assertEqual(snapshot["status"], "partial")
        self.assertIsNone(snapshot["economics"]["sol_price_usd"])
        self.assertTrue(any(item["severity"] == "data_gap" for item in snapshot["anomalies"]))

    def test_partial_rpc_batch_failure_marks_snapshot_partial(self) -> None:
        snapshot = collect(PartialRpcClient(), max_samples=12)
        rpc_source = next(item for item in snapshot["sources"] if item["id"] == "solana_rpc")
        self.assertEqual(snapshot["status"], "partial")
        self.assertIsNone(snapshot["network"]["total_supply_sol"])
        self.assertEqual(rpc_source["status"], "error")
        self.assertIn("supply", rpc_source["error"])
        self.assertTrue(any(item["metric"] == "solana_rpc" for item in snapshot["anomalies"]))

    def test_explicit_thresholds_are_reported(self) -> None:
        snapshot = {
            "performance": [],
            "network": {"validator_count": 100, "delinquent_validator_count": 3, "slot_time_ms": 600},
            "economics": {"sol_price_change_24h_pct": -9, "dex_volume_change_1d_pct": 25},
            "sources": [],
        }
        metrics = {item["metric"] for item in detect_anomalies(snapshot)}
        self.assertEqual(metrics, {"delinquent_validator_share", "slot_time_ms", "sol_price_change_24h_pct", "dex_volume_change_1d_pct"})

    def test_all_three_outputs_are_self_describing(self) -> None:
        snapshot = collect(FakeClient(), max_samples=12)
        with tempfile.TemporaryDirectory() as directory:
            paths = write_outputs(snapshot, Path(directory))
            html = paths["html"].read_text(encoding="utf-8")
            markdown = paths["markdown"].read_text(encoding="utf-8")
            self.assertIn("Solana Ecosystem Pulse", html)
            self.assertNotIn("__SNAPSHOT_JSON__", html)
            self.assertIn('id="source-table"', html)
            self.assertIn("## Source health", markdown)
            self.assertIn("daily active addresses require", render_markdown(snapshot))

    def test_embedded_remote_text_cannot_break_out_of_script(self) -> None:
        snapshot = collect(FakeClient(), max_samples=12)
        snapshot["news"][0]["title"] = "</script><script>alert(1)</script>"
        with tempfile.TemporaryDirectory() as directory:
            html = write_outputs(snapshot, Path(directory))["html"].read_text(encoding="utf-8")
        self.assertNotIn("</script><script>alert(1)</script>", html)
        self.assertIn("\\u003c/script>\\u003cscript>alert(1)\\u003c/script>", html)


if __name__ == "__main__":
    unittest.main()
