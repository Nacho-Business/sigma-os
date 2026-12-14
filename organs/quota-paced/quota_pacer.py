#!/usr/bin/env python3
"""quota_pacer.py - multi-window quota tripwires, cap governors, and failure quarantine.

Monitors 5h / weekly / monthly / daily-$ utilization, fires deduplicated
50/80/95% alarms, defaults to tripwire-only (allow=True unless cap_enforce=True),
and lets routers skip TTL-quarantined or capped models cleanly.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

THRESHOLDS = (50, 80, 95)


class AlarmLedger:
    """JSON-backed durable persistence adapter for deduplicated quota alarms."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load_seen(self) -> set[tuple[str, str, int]]:
        if not self.path.is_file():
            return set()
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            return {(str(r[0]), str(r[1]), int(r[2])) for r in rows if isinstance(r, list) and len(r) == 3}
        except (OSError, ValueError, json.JSONDecodeError):
            return set()

    def save_seen(self, seen: set[tuple[str, str, int]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = [[a, w, int(t)] for a, w, t in sorted(seen)]
        self.path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def evaluate_quota(
    account: str,
    windows: Mapping[str, float],
    *,
    cap_enforce: bool = False,
    seen_alarms: set[tuple[str, str, int]] | None = None,
    alarm_ledger: AlarmLedger | None = None,
) -> dict[str, Any]:
    """Evaluate window utilizations (0..100+ pct) and emit deduped alarms.

    With cap_enforce=False (default), returns advisory allow=True (tripwire only).
    Pass seen_alarms or a durable AlarmLedger to persist deduplication across restarts.
    """
    seen = alarm_ledger.load_seen() if alarm_ledger is not None else (seen_alarms if seen_alarms is not None else set())
    new_alarms: list[dict[str, Any]] = []
    tripped = False
    hard_blocked = False

    for win_name, pct_raw in sorted(windows.items()):
        pct = float(pct_raw)
        if pct >= 100.0:
            tripped = True
            if cap_enforce:
                hard_blocked = True
        for thresh in THRESHOLDS:
            if pct >= thresh:
                key = (account, win_name, thresh)
                if key not in seen:
                    seen.add(key)
                    new_alarms.append({
                        "account": account,
                        "window": win_name,
                        "threshold_pct": thresh,
                        "actual_pct": round(pct, 2),
                    })
    if alarm_ledger is not None and new_alarms:
        alarm_ledger.save_seen(seen)
    return {
        "account": account,
        "enforcement_mode": "hard_cap" if cap_enforce else "advisory_tripwire",
        "allow": not hard_blocked,
        "cap_tripped": tripped,
        "cap_enforce": cap_enforce,
        "new_alarms": new_alarms,
    }


class FailureQuarantine:
    """JSON-backed TTL quarantine store for degraded/broken models."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> dict[str, dict[str, Any]]:
        if not self.path.is_file():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def save(self, state: dict[str, dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def mark(self, model_id: str, reason: str, *, ttl_seconds: float = 1800.0, now: float | None = None) -> None:
        ts = time.time() if now is None else float(now)
        state = self.load()
        state[model_id] = {"until": ts + float(ttl_seconds), "reason": reason}
        self.save(state)

    def active_models(self, *, now: float | None = None) -> set[str]:
        ts = time.time() if now is None else float(now)
        state = self.load()
        return {m for m, meta in state.items() if float(meta.get("until", 0.0)) > ts}


def pick_model(
    candidates: Sequence[Mapping[str, Any]],
    quota_by_account: Mapping[str, Mapping[str, float]],
    *,
    cap_enforce_accounts: Mapping[str, bool] | None = None,
    quarantine: FailureQuarantine | None = None,
    now: float | None = None,
) -> Mapping[str, Any] | None:
    """Pick highest-priority healthy model: skips quarantined & hard-blocked, prefers free."""
    blocked_models = quarantine.active_models(now=now) if quarantine else set()
    enforce_map = cap_enforce_accounts or {}

    viable: list[tuple[int, int, Mapping[str, Any]]] = []
    for idx, cand in enumerate(candidates):
        mid = str(cand.get("id", ""))
        acct = str(cand.get("account", ""))
        if not mid or mid in blocked_models:
            continue
        wins = quota_by_account.get(acct, {})
        verdict = evaluate_quota(acct, wins, cap_enforce=bool(enforce_map.get(acct, False)))
        if not verdict["allow"]:
            continue
        tier_rank = 0 if cand.get("tier", "free") == "free" else 1
        viable.append((tier_rank, idx, cand))

    if not viable:
        return None
    viable.sort(key=lambda row: (row[0], row[1]))
    return viable[0][2]
