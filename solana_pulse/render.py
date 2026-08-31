from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


def _display(value: Any, digits: int = 2) -> str:
    if value is None:
        return "Unavailable"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.{digits}f}"
    return str(value)


def render_markdown(snapshot: dict[str, Any]) -> str:
    network = snapshot.get("network", {})
    economics = snapshot.get("economics", {})
    lines = [
        "# Solana Ecosystem Pulse",
        "",
        f"Generated: `{snapshot.get('generated_at')}` · Network: **{snapshot.get('network_name')}** · Status: **{snapshot.get('status')}**",
        "",
        "## Network health",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| RPC health | {_display(network.get('health'))} |",
        f"| Slot | {_display(network.get('absolute_slot'))} |",
        f"| Block height | {_display(network.get('block_height'))} |",
        f"| TPS | {_display(network.get('tps'))} |",
        f"| Non-vote TPS | {_display(network.get('non_vote_tps'))} |",
        f"| Slot time | {_display(network.get('slot_time_ms'))} ms |",
        f"| Epoch | {_display(network.get('epoch'))} ({_display(network.get('epoch_progress_pct'))}%) |",
        f"| Validators | {_display(network.get('active_validator_count'))} active / {_display(network.get('delinquent_validator_count'))} delinquent |",
        f"| Active stake | {_display(network.get('active_stake_sol'))} SOL |",
        "",
        "## Economic indicators",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| SOL price | ${_display(economics.get('sol_price_usd'))} |",
        f"| SOL 24h change | {_display(economics.get('sol_price_change_24h_pct'))}% |",
        f"| Market cap | ${_display(economics.get('sol_market_cap_usd'))} |",
        f"| TVL | ${_display(economics.get('tvl_usd'))} |",
        f"| DEX volume, 24h | ${_display(economics.get('dex_volume_24h_usd'))} |",
        f"| Fees, 24h | ${_display(economics.get('fees_24h_usd'))} |",
        f"| Protocol revenue, 24h | ${_display(economics.get('protocol_revenue_24h_usd'))} |",
        f"| Stablecoin supply | ${_display(economics.get('stablecoin_supply_usd'))} |",
        "",
        "## Detected conditions",
        "",
    ]
    anomalies = snapshot.get("anomalies", [])
    if anomalies:
        for item in anomalies:
            lines.append(
                f"- **{item.get('severity')}** `{item.get('metric')}`: {_display(item.get('value'))} — {item.get('rule')}"
            )
    else:
        lines.append("- No configured anomaly threshold was crossed in this snapshot.")

    lines.extend(["", "## Top validators by activated stake", "", "| Node | Stake (SOL) | Commission | State |", "|---|---:|---:|---|"])
    for item in snapshot.get("validators", []):
        node = str(item.get("node_pubkey") or "Unavailable")
        lines.append(
            f"| `{node[:12]}…` | {_display(item.get('activated_stake_sol'))} | {_display(item.get('commission_pct'))}% | {'delinquent' if item.get('delinquent') else 'current'} |"
        )

    lines.extend(["", "## Upgrade watch", ""])
    for item in snapshot.get("upgrades", []):
        lines.append(f"- [SIMD-{item.get('simd')}: {item.get('title')}]({item.get('url')}) — **{item.get('status')}**")

    lines.extend(["", "## Recent official news", ""])
    for item in snapshot.get("news", []):
        lines.append(f"- [{item.get('title')}]({item.get('url')}) — {item.get('published_at')}")

    lines.extend(["", "## Source health", "", "| Source | Status | Fetched | Latency |", "|---|---|---|---:|"])
    for item in snapshot.get("sources", []):
        lines.append(
            f"| [{item.get('label')}]({item.get('url')}) | {item.get('status')} | {item.get('fetched_at')} | {_display(item.get('latency_ms'), 0)} ms |"
        )

    lines.extend(
        [
            "",
            "## Methodology and limitations",
            "",
            f"- Anomalies: {snapshot.get('methodology', {}).get('anomaly_model')}",
            f"- Freshness: {snapshot.get('methodology', {}).get('freshness_policy')}",
            f"- Units: {snapshot.get('methodology', {}).get('units')}",
            "- Deliberately not included:",
        ]
    )
    for gap in snapshot.get("coverage", {}).get("not_included", []):
        lines.append(f"  - {gap}")
    lines.append("")
    return "\n".join(lines)


def render_html(snapshot: dict[str, Any], template_path: Path) -> str:
    template = template_path.read_text(encoding="utf-8")
    payload = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return template.replace("__SNAPSHOT_JSON__", payload).replace(
        "__GENERATED_AT__", html.escape(str(snapshot.get("generated_at") or "Unavailable"))
    )


def write_outputs(snapshot: dict[str, Any], output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    data_dir = output_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    package_dir = Path(__file__).resolve().parent
    paths = {
        "json": data_dir / "latest.json",
        "markdown": output_dir / "report.md",
        "html": output_dir / "index.html",
    }
    paths["json"].write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    paths["markdown"].write_text(render_markdown(snapshot), encoding="utf-8")
    paths["html"].write_text(render_html(snapshot, package_dir / "templates" / "dashboard.html"), encoding="utf-8")
    return paths
