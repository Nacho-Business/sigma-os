#!/usr/bin/env python3
"""compounding_loop.py - novelty dedupe, queue feeding, and thread-locked receipt chain."""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


def check_card_novelty(card: Mapping[str, Any], repo_root: Path) -> bool:
    """Return True if card proposes net-new work not already present in repo_root."""
    target_rel = str(card.get("target_path", "")).strip()
    symbol = str(card.get("symbol", "")).strip()
    if target_rel:
        target = (repo_root / target_rel).resolve()
        if target.is_file():
            if not symbol:
                return False
            text = target.read_text(encoding="utf-8", errors="replace")
            if symbol in text:
                return False
    return True


def feed_queue(
    cards: Sequence[Mapping[str, Any]],
    queue_path: Path,
    repo_root: Path,
) -> dict[str, int]:
    """Deduplicate against existing queue + repo files and enqueue novel actionable cards."""
    seen_ids: set[str] = set()
    if queue_path.is_file():
        for line in queue_path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                seen_ids.add(str(json.loads(line).get("id", "")))
            except json.JSONDecodeError:
                continue

    enqueued = 0
    skipped_dup = 0
    skipped_already_in_repo = 0
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    with queue_path.open("a", encoding="utf-8") as fh:
        for card in cards:
            cid = str(card.get("id", "")).strip()
            if not cid or cid in seen_ids:
                skipped_dup += 1
                continue
            if not check_card_novelty(card, repo_root):
                skipped_already_in_repo += 1
                continue
            seen_ids.add(cid)
            fh.write(json.dumps(dict(card), sort_keys=True) + "\n")
            enqueued += 1

    return {
        "enqueued": enqueued,
        "skipped_dup": skipped_dup,
        "skipped_already_in_repo": skipped_already_in_repo,
    }


class ThreadSafeReceiptChain:
    """Thread-locked append-only SHA-256 hash chain so parallel workers never fork."""

    def __init__(self, chain_path: Path) -> None:
        self.chain_path = chain_path
        self._lock = threading.Lock()

    def _head_locked(self) -> tuple[int, str]:
        if not self.chain_path.is_file():
            return 0, "GENESIS"
        lines = [ln for ln in self.chain_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if not lines:
            return 0, "GENESIS"
        last = json.loads(lines[-1])
        return len(lines), str(last["hash"])

    def append(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        with self._lock:
            seq, prev_hash = self._head_locked()
            body = {
                "seq": seq,
                "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "prev_hash": prev_hash,
                "payload": dict(payload),
            }
            canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
            body["hash"] = hashlib.sha256(canonical).hexdigest()
            self.chain_path.parent.mkdir(parents=True, exist_ok=True)
            with self.chain_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(body, sort_keys=True) + "\n")
            return body

    def verify(self) -> tuple[bool, int]:
        if not self.chain_path.is_file():
            return True, 0
        expected_prev = "GENESIS"
        lines = [ln for ln in self.chain_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        for idx, line in enumerate(lines):
            row = json.loads(line)
            if row.get("seq") != idx or row.get("prev_hash") != expected_prev:
                return False, idx
            check_body = {
                "seq": row["seq"],
                "ts": row["ts"],
                "prev_hash": row["prev_hash"],
                "payload": row["payload"],
            }
            canonical = json.dumps(check_body, sort_keys=True, separators=(",", ":")).encode("utf-8")
            digest = hashlib.sha256(canonical).hexdigest()
            if row.get("hash") != digest:
                return False, idx
            expected_prev = digest
        return True, len(lines)
