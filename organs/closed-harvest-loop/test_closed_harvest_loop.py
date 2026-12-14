#!/usr/bin/env python3
"""Tests for organs/closed-harvest-loop modules."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from compounding_loop import ThreadSafeReceiptChain, feed_queue
from probation_ratchet import evaluate_probation, is_inflation, is_underclaim
from wave_consumer import consume_inbox


def test_wave_consumer_idempotent_and_caps_refusals(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    items = [
        {"kind": "steal", "title": "Add lock"},
        {"kind": "bank", "status": "refusal", "key": "chunk_summarize", "seq": 1},
        {"kind": "bank", "status": "refusal", "key": "chunk_summarize", "seq": 2},
        {"kind": "bank", "status": "refusal", "key": "chunk_summarize", "seq": 3},
        {"kind": "bank", "status": "refusal", "key": "chunk_summarize", "seq": 4},
    ]
    (inbox / "batch.jsonl").write_text("\n".join(json.dumps(x) for x in items) + "\n", encoding="utf-8")
    digest = tmp_path / "WAVE_DIGEST.md"
    ledger = tmp_path / "index_events.jsonl"

    r1 = consume_inbox(inbox, digest, ledger, max_refusals_per_key=2)
    assert r1["consumed"] == 3 and r1["refusal_capped"] == 2
    assert "Newly consumed: 3" in digest.read_text(encoding="utf-8")

    # Second tick over same inbox consumes zero duplicates.
    r2 = consume_inbox(inbox, digest, ledger, max_refusals_per_key=2)
    assert r2["consumed"] == 0


def test_non_inflation_probation_allows_underclaim_blocks_inflation() -> None:
    assert is_underclaim(0, 1) and not is_inflation(0, 1)
    assert is_inflation(2, 1) and not is_underclaim(2, 1)

    honest_underclaims = [{"self_grade": 0, "outside_grade": 1}] * 10
    assert evaluate_probation(honest_underclaims, gate_mode="non_inflation")["passed"] is True
    assert evaluate_probation(honest_underclaims, gate_mode="exact_match")["passed"] is False

    inflated = [{"self_grade": 1, "outside_grade": 0}] * 3 + [{"self_grade": 1, "outside_grade": 1}] * 7
    assert evaluate_probation(inflated, gate_mode="non_inflation")["status"] == "pause"


def test_novelty_dedupe_and_concurrent_receipt_chain(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src/already.py").write_text("def implemented_func():\n    return 1\n", encoding="utf-8")
    queue = tmp_path / "QUEUE.jsonl"

    cards = [
        {"id": "c1", "target_path": "src/already.py", "symbol": "implemented_func"},
        {"id": "c2", "target_path": "src/missing.py", "symbol": "todo_func"},
        {"id": "c2", "target_path": "src/missing.py", "symbol": "todo_func"},
    ]
    res = feed_queue(cards, queue, repo)
    assert res == {"enqueued": 1, "skipped_dup": 1, "skipped_already_in_repo": 1}

    chain = ThreadSafeReceiptChain(tmp_path / "chain.jsonl")
    errors: list[Exception] = []

    def worker(wid: int) -> None:
        try:
            for step in range(8):
                chain.append({"worker": wid, "step": step})
        except Exception as exc:  # pragma: no cover - surfaced in assert
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    ok, count = chain.verify()
    assert ok is True and count == 32
