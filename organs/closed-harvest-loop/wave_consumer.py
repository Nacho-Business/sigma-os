#!/usr/bin/env python3
"""wave_consumer.py - idempotent inbox digest + op='consume' receipt emitter."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _item_hash(item: dict[str, Any]) -> str:
    raw = json.dumps(item, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def load_consumed_hashes(ledger_path: Path) -> set[str]:
    """Read already-consumed item hashes from the append-only ledger."""
    if not ledger_path.is_file():
        return set()
    seen: set[str] = set()
    for line in ledger_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("op") == "consume" and row.get("item_hash"):
            seen.add(str(row["item_hash"]))
    return seen


def consume_inbox(
    inbox_dir: Path,
    digest_path: Path,
    ledger_path: Path,
    *,
    max_refusals_per_key: int = 2,
) -> dict[str, int]:
    """Digest new JSON/JSONL inbox items and append op='consume' receipts."""
    already = load_consumed_hashes(ledger_path)
    new_items: list[tuple[str, dict[str, Any]]] = []
    refusal_counts: dict[str, int] = {}

    for src in sorted(inbox_dir.glob("*.json*")):
        if src.name.endswith("_DIGEST.md"):
            continue
        lines = (
            src.read_text(encoding="utf-8", errors="replace").splitlines()
            if src.suffix == ".jsonl"
            else [src.read_text(encoding="utf-8", errors="replace")]
        )
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            rows = obj if isinstance(obj, list) else [obj]
            for item in rows:
                if not isinstance(item, dict):
                    continue
                if item.get("status") == "refusal" and item.get("key"):
                    k = str(item["key"])
                    refusal_counts[k] = refusal_counts.get(k, 0) + 1
                    if refusal_counts[k] > max_refusals_per_key:
                        continue
                h = _item_hash(item)
                if h not in already:
                    already.add(h)
                    new_items.append((h, item))

    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if new_items:
        with ledger_path.open("a", encoding="utf-8") as fh:
            for h, item in new_items:
                receipt = {
                    "ts": ts,
                    "op": "consume",
                    "item_hash": h,
                    "kind": item.get("kind", "note"),
                    "title": str(item.get("title", ""))[:120],
                }
                fh.write(json.dumps(receipt, sort_keys=True) + "\n")

    digest_lines = [
        "# WAVE DIGEST",
        "",
        f"Updated: {ts} | Newly consumed: {len(new_items)}",
        "",
    ]
    for h, item in new_items[:50]:
        title = str(item.get("title") or item.get("summary") or h)
        digest_lines.append(f"- `{h}` [{item.get('kind', 'note')}] {title}")
    digest_path.parent.mkdir(parents=True, exist_ok=True)
    digest_path.write_text("\n".join(digest_lines) + "\n", encoding="utf-8")

    return {"consumed": len(new_items), "refusal_capped": sum(max(0, v - max_refusals_per_key) for v in refusal_counts.values())}
