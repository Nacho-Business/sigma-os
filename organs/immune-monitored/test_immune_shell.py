#!/usr/bin/env python3
"""Tests for organs/immune-monitored/immune_shell.py."""
from __future__ import annotations

import json
from pathlib import Path

from immune_shell import check_fleet, check_organ


def test_heartbeat_pause_stale_and_corrupt(tmp_path: Path) -> None:
    hb_ok = tmp_path / "ok.json"
    hb_ok.write_text(json.dumps({"ts": 1000.0, "healthy": True}), encoding="utf-8")

    hb_stale = tmp_path / "stale.json"
    hb_stale.write_text(json.dumps({"ts": 100.0, "healthy": True}), encoding="utf-8")

    hb_corrupt = tmp_path / "bad.json"
    hb_corrupt.write_text("{not-json", encoding="utf-8")

    pause = tmp_path / "pause_pixel.off"
    pause.write_text("maintenance\n", encoding="utf-8")

    specs = [
        {"name": "worker_a", "kind": "heartbeat", "heartbeat_file": str(hb_ok), "max_age_seconds": 300},
        {"name": "pixel_seat", "kind": "heartbeat", "heartbeat_file": str(tmp_path / "missing.json"), "pause_file": str(pause)},
        {"name": "worker_b", "kind": "heartbeat", "heartbeat_file": str(hb_stale), "max_age_seconds": 300},
        {"name": "worker_c", "kind": "heartbeat", "heartbeat_file": str(hb_corrupt), "max_age_seconds": 300},
        {"name": "web_door", "kind": "http", "url": "http://127.0.0.1:8765/"},
    ]

    summary = check_fleet(specs, now=1100.0, http_get=lambda _u: 200)
    assert summary["ok"] is False
    assert summary["counts"] == {"healthy": 2, "paused": 1, "unhealthy": 1, "degraded": 1}
    by_name = {r["name"]: r for r in summary["organs"]}
    assert by_name["pixel_seat"]["status"] == "paused"
    assert by_name["worker_b"]["status"] == "unhealthy"
    assert "heartbeat unreadable" in by_name["worker_c"]["detail"]


def test_fleet_ok_when_only_healthy_and_paused(tmp_path: Path) -> None:
    pause = tmp_path / "paused.flag"
    pause.write_text("1", encoding="utf-8")
    r = check_organ({"name": "opt_organ", "kind": "http", "url": "http://127.0.0.1:1/", "pause_file": str(pause)})
    assert r["status"] == "paused"
    fleet = check_fleet([{"name": "opt_organ", "kind": "http", "url": "http://127.0.0.1:1/", "pause_file": str(pause)}])
    assert fleet["ok"] is True


def test_http_probe_rejects_disallowed_schemes_hosts_and_metadata_ip() -> None:
    called: list[str] = []

    def _never(url: str) -> int:
        called.append(url)
        return 200

    for bad_url in (
        "file:///etc/passwd",
        "http://169.254.169.254/latest/meta-data/",
        "https://example.com/status",
        "not-a-url",
    ):
        res = check_organ({"name": "bad_http", "kind": "http", "url": bad_url}, http_get=_never)
        assert res["status"] == "degraded"
        assert "prohibited probe destination" in res["detail"]
    assert called == []
