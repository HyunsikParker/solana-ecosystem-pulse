from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .collector import collect
from .http import HttpClient
from .render import write_outputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the Solana Ecosystem Pulse dashboard and reports.")
    parser.add_argument("--output-dir", type=Path, default=Path("public"))
    parser.add_argument("--timeout", type=float, default=18.0)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--max-samples", type=int, default=60)
    args = parser.parse_args(argv)
    if not 5 <= args.max_samples <= 720:
        parser.error("--max-samples must be between 5 and 720")

    snapshot = collect(HttpClient(timeout=args.timeout, retries=args.retries), max_samples=args.max_samples)
    outputs = write_outputs(snapshot, args.output_dir)
    receipt = {
        "status": snapshot["status"],
        "generated_at": snapshot["generated_at"],
        "sources": len(snapshot.get("sources", [])),
        "source_errors": sum(item.get("status") != "ok" for item in snapshot.get("sources", [])),
        "outputs": {name: str(path) for name, path in outputs.items()},
    }
    print(json.dumps(receipt, sort_keys=True))
    return 0 if snapshot.get("network", {}).get("absolute_slot") is not None else 2


if __name__ == "__main__":
    sys.exit(main())
