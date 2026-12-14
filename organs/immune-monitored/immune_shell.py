#!/usr/bin/env python3
"""immune_shell.py - tri-state organ monitor with explicit pause-file and error hygiene."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

DEFAULT_ALLOWED_PROBE_HOSTS = ("127.0.0.1", "localhost", "::1")


def _validate_probe_url(url: str, allowed_hosts: Iterable[str]) -> str | None:
    """Validate http/https URL against explicit host allowlist before probing."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        return f"prohibited probe destination: unsupported scheme {parsed.scheme!r}"
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return "prohibited probe destination: missing hostname"
    allowed = {h.strip().lower() for h in allowed_hosts if h.strip()}
    if host not in allowed:
        return f"prohibited probe destination: host {host!r} not in allowlist"
    return None


def check_organ(
    spec: Mapping[str, Any],
    *,
    now: float | None = None,
    http_get: Callable[[str], int] | None = None,
    allowed_hosts: Iterable[str] = DEFAULT_ALLOWED_PROBE_HOSTS,
) -> dict[str, Any]:
    """Evaluate one organ spec and return {name, status, detail}."""
    name = str(spec.get("name", "<unnamed>"))
    pause_file = spec.get("pause_file")
    if pause_file:
        p = Path(str(pause_file))
        try:
            if p.exists():
                return {"name": name, "status": "paused", "detail": f"pause marker present: {p.name}"}
        except OSError as exc:
            return {"name": name, "status": "degraded", "detail": f"pause marker unreadable: {exc}"}

    kind = str(spec.get("kind", "heartbeat"))
    if kind == "heartbeat":
        hb_raw = spec.get("heartbeat_file")
        if not hb_raw:
            return {"name": name, "status": "degraded", "detail": "missing heartbeat_file"}
        hb = Path(str(hb_raw))
        max_age = float(spec.get("max_age_seconds", 600.0))
        ts_now = time.time() if now is None else float(now)
        try:
            payload = json.loads(hb.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"name": name, "status": "unhealthy", "detail": "heartbeat file missing"}
        except (OSError, json.JSONDecodeError) as exc:
            return {"name": name, "status": "degraded", "detail": f"heartbeat unreadable: {exc}"}
        if not isinstance(payload, dict) or "ts" not in payload:
            return {"name": name, "status": "degraded", "detail": "heartbeat missing numeric ts"}
        try:
            age = ts_now - float(payload["ts"])
        except (TypeError, ValueError) as exc:
            return {"name": name, "status": "degraded", "detail": f"invalid ts: {exc}"}
        if age > max_age:
            return {"name": name, "status": "unhealthy", "detail": f"stale heartbeat ({age:.1f}s > {max_age:.1f}s)"}
        if payload.get("healthy") is False:
            return {"name": name, "status": "unhealthy", "detail": str(payload.get("reason", "reported unhealthy"))}
        return {"name": name, "status": "healthy", "detail": f"age={age:.1f}s"}

    if kind == "http":
        url = str(spec.get("url", ""))
        err = _validate_probe_url(url, allowed_hosts)
        if err is not None:
            return {"name": name, "status": "degraded", "detail": err}
        try:
            if http_get is not None:
                code = int(http_get(url))
            else:
                with urllib.request.urlopen(url, timeout=5) as resp:
                    code = int(resp.status)
        except Exception as exc:  # noqa: BLE001 - explicit surface required
            return {"name": name, "status": "unhealthy", "detail": f"http probe error: {exc}"}
        return {
            "name": name,
            "status": "healthy" if 200 <= code < 300 else "unhealthy",
            "detail": f"http={code}",
        }

    return {"name": name, "status": "degraded", "detail": f"unknown organ kind: {kind}"}


def check_fleet(
    specs: Sequence[Mapping[str, Any]],
    *,
    now: float | None = None,
    http_get: Callable[[str], int] | None = None,
    allowed_hosts: Iterable[str] = DEFAULT_ALLOWED_PROBE_HOSTS,
) -> dict[str, Any]:
    """Check all configured organs and summarize healthy/paused/unhealthy/degraded."""
    results = [check_organ(s, now=now, http_get=http_get, allowed_hosts=allowed_hosts) for s in specs]
    counts = {"healthy": 0, "paused": 0, "unhealthy": 0, "degraded": 0}
    for row in results:
        st = row["status"]
        counts[st] = counts.get(st, 0) + 1
    ok = counts["unhealthy"] == 0 and counts["degraded"] == 0
    return {"ok": ok, "counts": counts, "organs": results}
