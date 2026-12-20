"""Cold pytest verifier for organs/replay-gated-routing."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import standing_wave_replay as swr


def _handoff(idx: int, ts: str, t_fast: float = 18.0, t_slow: float = 28.0) -> dict:
    return {
        "handoff_id": f"H-{idx:03d}",
        "ts_utc": ts,
        "chunks": {"c1": 1048576, "c2": 1048576},
        "present_chunks": {"node-a": ["c1", "c2"], "node-b": ["c1"], "node-c": []},
        "queue_wait_s": {"node-a": 2.0, "node-b": 4.0, "node-c": 1.0},
        "replays": [
            {"triple": ["node-a", "node-b", "node-a"], "transfer_bytes": 1048576, "time_to_verified_receipt_s": t_fast, "verified_ok": True},
            {"triple": ["node-a", "node-c", "node-a"], "transfer_bytes": 2097152, "time_to_verified_receipt_s": t_slow, "verified_ok": True},
        ],
    }


def _transfers() -> list[dict]:
    rows = []
    for i in range(4):
        ts = f"2026-12-19T10:0{i}:00Z"
        rows.append({"ts_utc": ts, "src": "node-a", "dst": "node-b", "bytes_sent": 1048576, "duration_s": 0.10})
        rows.append({"ts_utc": ts, "src": "node-a", "dst": "node-c", "bytes_sent": 1048576, "duration_s": 5.0})
    rows.append({"ts_utc": "2026-12-19T10:05:00Z", "src": "node-a", "dst": "node-b", "bytes_sent": 1048576, "duration_s": 60.0})
    return rows


def test_adopt_and_embargo_and_survivor_bias():
    tx = _transfers()
    tx.append({"ts_utc": "2026-12-19T12:00:00Z", "ts_end_utc": "2026-12-21T00:00:00Z", "src": "node-a", "dst": "node-b", "bytes_sent": 1048576, "duration_s": 9999.0})
    hs = [_handoff(i, f"2026-12-20T0{i // 10}:{i % 10}0:00Z") for i in range(40)]
    report, rc = swr.run_replay(tx, hs, train_frac=0.60, min_holdout=15)
    assert rc == 0 and report["verdict"] == "ADOPT_DIRECT_LOCALITY"
    assert report["train_transfers_used"] == 9

    hs[-1]["replays"][0]["verified_ok"] = False
    report2, rc2 = swr.run_replay(tx, hs, train_frac=0.60, min_holdout=15)
    assert rc2 == 1 and report2["selected_failed_replays"]["candidate"] == 1


def test_min_transfer_bytes_and_insufficient_data():
    links = swr.PairwiseLinkTable.fit(_transfers())
    h = _handoff(0, "2026-12-20T00:00:00Z")
    assert swr.score_direct_locality(h, ("node-a", "node-c", "node-a"), links, min_transfer_bytes=10 * 1024 * 1024) == swr.score_availability_only(h, ("node-a", "node-c", "node-a"), links)
    _, rc = swr.run_replay(_transfers(), [h], min_holdout=15)
    assert rc == 2


def test_record_transfer_cli(tmp_path: Path):
    out = tmp_path / "transfers.jsonl"
    p = subprocess.run([sys.executable, str(HERE / "standing_wave_replay.py"), "--transfers", str(out), "--record-transfer", "node-a", "node-b", "1048576", "0.25"], capture_output=True, text=True, check=False)
    assert p.returncode == 0
    rows = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert rows["bytes_sent"] == 1048576 and rows["ts_utc"] <= rows["ts_end_utc"]
