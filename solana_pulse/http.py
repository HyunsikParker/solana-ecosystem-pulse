from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass
class SourceObservation:
    id: str
    label: str
    url: str
    fetched_at: str
    status: str
    latency_ms: int
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class FetchError(RuntimeError):
    pass


class HttpClient:
    """Small auditable HTTP client with bounded retries and source receipts."""

    def __init__(self, timeout: float = 18.0, retries: int = 2) -> None:
        self.timeout = timeout
        self.retries = retries
        self.observations: list[SourceObservation] = []

    def _request(
        self,
        source_id: str,
        label: str,
        url: str,
        *,
        payload: Any | None = None,
        accept: str = "application/json",
    ) -> bytes:
        body = None
        headers = {
            "Accept": accept,
            "User-Agent": "SolanaPulse/1.0 (+https://github.com/HyunsikParker/solana-ecosystem-pulse)",
        }
        if payload is not None:
            body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"

        started = time.monotonic()
        last_error = "unknown fetch error"
        for attempt in range(self.retries + 1):
            try:
                request = urllib.request.Request(url, data=body, headers=headers)
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    raw = response.read()
                    status = getattr(response, "status", 200)
                    if status < 200 or status >= 300:
                        raise FetchError(f"HTTP {status}")
                    latency_ms = int((time.monotonic() - started) * 1000)
                    self.observations.append(
                        SourceObservation(source_id, label, url, utc_now(), "ok", latency_ms)
                    )
                    return raw
            except (TimeoutError, urllib.error.URLError, urllib.error.HTTPError, FetchError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"[:240]
                if attempt < self.retries:
                    time.sleep(0.4 * (2**attempt))

        latency_ms = int((time.monotonic() - started) * 1000)
        self.observations.append(
            SourceObservation(source_id, label, url, utc_now(), "error", latency_ms, last_error)
        )
        raise FetchError(last_error)

    def json(
        self,
        source_id: str,
        label: str,
        url: str,
        *,
        payload: Any | None = None,
    ) -> Any:
        raw = self._request(source_id, label, url, payload=payload)
        try:
            return json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            observation = self.observations[-1]
            observation.status = "error"
            observation.error = f"invalid JSON: {exc}"[:240]
            raise FetchError(observation.error) from exc

    def text(self, source_id: str, label: str, url: str) -> str:
        raw = self._request(source_id, label, url, accept="text/plain, application/rss+xml, text/xml")
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            observation = self.observations[-1]
            observation.status = "error"
            observation.error = "response was not UTF-8"
            raise FetchError(observation.error) from exc
