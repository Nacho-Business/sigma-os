#!/usr/bin/env python3
"""Tests for organs/quota-paced/quota_pacer.py."""
from __future__ import annotations

from pathlib import Path

from quota_pacer import FailureQuarantine, evaluate_quota, pick_model


def test_deduped_alarms_and_tripwire_vs_hard_stop() -> None:
    seen: set[tuple[str, str, int]] = set()
    r1 = evaluate_quota("acct-a", {"5h": 82.0, "weekly": 40.0}, cap_enforce=False, seen_alarms=seen)
    assert r1["allow"] is True and r1["cap_tripped"] is False
    assert [a["threshold_pct"] for a in r1["new_alarms"]] == [50, 80]

    # Re-polling below 95% emits zero duplicate alarms.
    r2 = evaluate_quota("acct-a", {"5h": 89.0, "weekly": 49.0}, cap_enforce=False, seen_alarms=seen)
    assert r2["new_alarms"] == []

    # Crossing 100%: tripwire by default (allow=True), hard block only when cap_enforce=True.
    soft = evaluate_quota("acct-a", {"5h": 100.0}, cap_enforce=False, seen_alarms=seen)
    assert soft["allow"] is True and soft["cap_tripped"] is True
    assert [a["threshold_pct"] for a in soft["new_alarms"]] == [95]

    hard = evaluate_quota("acct-a", {"5h": 100.0}, cap_enforce=True, seen_alarms=seen)
    assert hard["allow"] is False and hard["cap_tripped"] is True


def test_quarantine_ttl_and_free_first_router(tmp_path: Path) -> None:
    q = FailureQuarantine(tmp_path / "quarantine.json")
    q.mark("free/broken", "HTTP 404", ttl_seconds=600, now=1000.0)

    candidates = [
        {"id": "paid/frontier", "account": "paid", "tier": "paid"},
        {"id": "free/broken", "account": "free-a", "tier": "free"},
        {"id": "free/healthy", "account": "free-b", "tier": "free"},
    ]
    quotas = {"paid": {"daily": 10.0}, "free-a": {"weekly": 10.0}, "free-b": {"weekly": 20.0}}

    # Before TTL expiry, skips free/broken and picks free/healthy ahead of paid/frontier.
    picked = pick_model(candidates, quotas, quarantine=q, now=1200.0)
    assert picked is not None and picked["id"] == "free/healthy"

    # Hard-cap free-b and advance past TTL: free/broken recovers cleanly.
    picked2 = pick_model(
        candidates,
        {"paid": {"daily": 10.0}, "free-a": {"weekly": 10.0}, "free-b": {"weekly": 100.0}},
        cap_enforce_accounts={"free-b": True},
        quarantine=q,
        now=1700.0,
    )
    assert picked2 is not None and picked2["id"] == "free/broken"
