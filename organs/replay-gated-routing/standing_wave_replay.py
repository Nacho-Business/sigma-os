#!/usr/bin/env python3
"""Pure-stdlib chronological replay harness for mesh handoff placement.

Compares placement scorers side-by-side on paired executed replays held out
strictly after a calibration cutoff timestamp. Scores all attempted replays
(preventing survivor bias), gates promotion on verified_ok_rate non-regression,
and supports passive JSONL transfer logging via --record-transfer.
"""
from __future__ import annotations

import argparse
import datetime
import json
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Protocol

Triple = tuple[str, str, str]


@dataclass(frozen=True)
class LinkModel:
    alpha_s: float
    bytes_per_s: float
    samples: int


class Scorer(Protocol):
    def __call__(self, handoff: dict, triple: Triple, links: "PairwiseLinkTable") -> float:
        ...


class PairwiseLinkTable:
    def __init__(self, pairs: dict[tuple[str, str], LinkModel], fallback: LinkModel) -> None:
        self.pairs = pairs
        self.fallback = fallback
        self.uncalibrated_lookups = 0

    @classmethod
    def fit(cls, transfers: Iterable[dict], min_samples: int = 3) -> "PairwiseLinkTable":
        grouped: dict[tuple[str, str], list[tuple[int, float]]] = {}
        all_obs: list[tuple[int, float]] = []
        for row in transfers:
            src, dst = row.get("src"), row.get("dst")
            if not isinstance(src, str) or not isinstance(dst, str) or src == dst:
                continue
            try:
                b, dur = int(row["bytes_sent"]), float(row["duration_s"])
            except (KeyError, TypeError, ValueError):
                continue
            if b <= 0 or dur <= 0:
                continue
            grouped.setdefault((src, dst), []).append((b, dur))
            all_obs.append((b, dur))
        if not all_obs:
            raise ValueError("Training split contains no valid non-local transfers.")

        def _fit_group(obs: list[tuple[int, float]]) -> LinkModel:
            durs = sorted(d for _, d in obs)
            rates = [b / d for b, d in obs]
            p10_idx = max(0, int(0.10 * (len(durs) - 1)))
            alpha = min(durs[p10_idx], 0.5 * statistics.median(durs))
            return LinkModel(alpha_s=alpha, bytes_per_s=max(statistics.median(rates), 1.0), samples=len(obs))

        return cls(
            pairs={k: _fit_group(v) for k, v in grouped.items() if len(v) >= min_samples},
            fallback=_fit_group(all_obs),
        )

    def predict_s(self, src: str, dst: str, num_bytes: int) -> float:
        if src == dst or num_bytes <= 0:
            return 0.0
        model = self.pairs.get((src, dst))
        if model is None:
            self.uncalibrated_lookups += 1
            model = self.fallback
        return model.alpha_s + (num_bytes / model.bytes_per_s)


def missing_bytes(chunks: dict[str, int], cached_hashes: Iterable[str]) -> int:
    cached = set(cached_hashes)
    return sum(int(size) for h, size in chunks.items() if h not in cached)


def score_availability_only(handoff: dict, triple: Triple, _links: PairwiseLinkTable) -> float:
    q = handoff["queue_wait_s"]
    b, v, c = triple
    return float(q[b]) + float(q[v]) + float(q[c])


def score_direct_locality(
    handoff: dict,
    triple: Triple,
    links: PairwiseLinkTable,
    min_transfer_bytes: int = 0,
) -> float:
    b, v, c = triple
    chunks, present, q = handoff["chunks"], handoff["present_chunks"], handoff["queue_wait_s"]
    comp = handoff.get("compute_s") or {}
    total_bytes = sum(int(sz) for sz in chunks.values())
    if min_transfer_bytes > 0 and total_bytes < min_transfer_bytes:
        t_bv = t_c = 0.0
    else:
        m_v = missing_bytes(chunks, present.get(v, ()))
        t_bv = links.predict_s(b, v, m_v)
        m_c = missing_bytes(chunks, present.get(c, ()))
        t_c = min(links.predict_s(b, c, m_c), links.predict_s(v, c, m_c))
    compute_term = float(comp.get(b, 0.0)) + float(comp.get(v, 0.0)) + float(comp.get(c, 0.0))
    return t_bv + t_c + compute_term + float(q[b]) + float(q[v]) + float(q[c])


SCORERS: dict[str, Scorer] = {
    "availability_only": score_availability_only,
    "direct_locality": score_direct_locality,
}


def kendall_tau(xs: list[float], ys: list[float]) -> float:
    concordant = discordant = 0
    for i in range(len(xs)):
        for j in range(i + 1, len(xs)):
            dx, dy = xs[i] - xs[j], ys[i] - ys[j]
            if dx == 0 or dy == 0:
                continue
            if dx * dy > 0:
                concordant += 1
            else:
                discordant += 1
    denom = concordant + discordant
    return (concordant - discordant) / denom if denom else 0.0


def evaluate_holdout(
    holdout: list[dict],
    links: PairwiseLinkTable,
    baseline_fn: Scorer,
    candidate_fn: Scorer,
) -> dict:
    flips = paired_wins = paired_total = attempted = base_ok_n = cand_ok_n = 0
    base_times: list[float] = []
    cand_times: list[float] = []
    base_bytes: list[int] = []
    cand_bytes: list[int] = []
    base_scores: list[float] = []
    cand_scores: list[float] = []
    actual_times: list[float] = []

    for h in holdout:
        replays = [r for r in h.get("replays", []) if r.get("triple")]
        if not replays:
            continue
        sb_rows, sc_rows = [], []
        for r in replays:
            triple: Triple = tuple(r["triple"])  # type: ignore[assignment]
            sb, sc = baseline_fn(h, triple, links), candidate_fn(h, triple, links)
            sb_rows.append((sb, r))
            sc_rows.append((sc, r))
            if r.get("verified_ok"):
                base_scores.append(sb)
                cand_scores.append(sc)
                actual_times.append(float(r["time_to_verified_receipt_s"]))
        pick_b = min(sb_rows, key=lambda x: x[0])[1]
        pick_c = min(sc_rows, key=lambda x: x[0])[1]
        attempted += 1
        b_ok, c_ok = bool(pick_b.get("verified_ok")), bool(pick_c.get("verified_ok"))
        base_ok_n += int(b_ok)
        cand_ok_n += int(c_ok)
        if b_ok and c_ok:
            base_times.append(float(pick_b["time_to_verified_receipt_s"]))
            cand_times.append(float(pick_c["time_to_verified_receipt_s"]))
            base_bytes.append(int(pick_b["transfer_bytes"]))
            cand_bytes.append(int(pick_c["transfer_bytes"]))
        if len(replays) >= 2:
            paired_total += 1
            if pick_b["triple"] != pick_c["triple"]:
                flips += 1
                if c_ok and (not b_ok or pick_c["time_to_verified_receipt_s"] < pick_b["time_to_verified_receipt_s"]):
                    paired_wins += 1

    ok_rate = {
        "baseline": base_ok_n / attempted if attempted else 0.0,
        "candidate": cand_ok_n / attempted if attempted else 0.0,
    }
    failed = {"baseline": attempted - base_ok_n, "candidate": attempted - cand_ok_n}
    if not base_times:
        return {
            "status": "INSUFFICIENT_DATA",
            "reason": "no_verified_holdout_handoffs",
            "holdout_attempted_handoffs": attempted,
            "holdout_verified_handoffs": 0,
            "paired_handoffs": paired_total,
            "verified_ok_rate": ok_rate,
            "selected_failed_replays": failed,
            "uncalibrated_pair_lookups": links.uncalibrated_lookups,
        }

    def _p95(vals: list[float]) -> float:
        s = sorted(vals)
        return s[min(len(s) - 1, int(0.95 * (len(s) - 1)))]

    med_bt, med_ct = statistics.median(base_times), statistics.median(cand_times)
    med_bb, med_cb = statistics.median(base_bytes), statistics.median(cand_bytes)
    return {
        "holdout_attempted_handoffs": attempted,
        "holdout_verified_handoffs": len(base_times),
        "paired_handoffs": paired_total,
        "decision_flip_rate": flips / paired_total if paired_total else 0.0,
        "flipped_win_rate": paired_wins / flips if flips else 0.0,
        "verified_ok_rate": ok_rate,
        "selected_failed_replays": failed,
        "median_time_s": {"baseline": med_bt, "candidate": med_ct},
        "p95_time_s": {"baseline": _p95(base_times), "candidate": _p95(cand_times)},
        "median_transfer_bytes": {"baseline": med_bb, "candidate": med_cb},
        "time_reduction_pct": ((med_bt - med_ct) / med_bt * 100.0) if med_bt else 0.0,
        "bytes_reduction_pct": ((med_bb - med_cb) / med_bb * 100.0) if med_bb else 0.0,
        "kendall_tau": {
            "baseline": kendall_tau(base_scores, actual_times),
            "candidate": kendall_tau(cand_scores, actual_times),
        },
        "uncalibrated_pair_lookups": links.uncalibrated_lookups,
    }


def record_transfer_event(
    out_path: Path,
    *,
    src: str,
    dst: str,
    bytes_sent: int,
    duration_s: float,
    ts_utc: str | None = None,
    ts_end_utc: str | None = None,
) -> dict:
    if not src or not dst or bytes_sent <= 0 or duration_s <= 0:
        raise ValueError("Transfer record requires non-empty src/dst and positive bytes_sent/duration_s.")
    end_iso = ts_end_utc or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if ts_utc is None:
        end_dt = datetime.datetime.fromisoformat(end_iso.replace("Z", "+00:00"))
        ts_utc = (end_dt - datetime.timedelta(seconds=float(duration_s))).strftime("%Y-%m-%dT%H:%M:%SZ")
    row = {
        "ts_utc": ts_utc,
        "ts_end_utc": end_iso,
        "src": str(src),
        "dst": str(dst),
        "bytes_sent": int(bytes_sent),
        "duration_s": round(float(duration_s), 6),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    return row


def load_jsonl(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def run_replay(
    transfers: list[dict],
    handoffs: list[dict],
    train_frac: float = 0.60,
    min_holdout: int = 15,
    baseline_name: str = "availability_only",
    candidate_name: str = "direct_locality",
    min_transfer_bytes: int = 0,
) -> tuple[dict, int]:
    handoffs_sorted = sorted(handoffs, key=lambda r: r["ts_utc"])
    cut_idx = int(len(handoffs_sorted) * train_frac)
    holdout = handoffs_sorted[cut_idx:]
    if cut_idx <= 0 or len(holdout) < min_holdout:
        return {
            "status": "INSUFFICIENT_DATA",
            "reason": "insufficient_holdout_handoffs",
            "total_handoffs": len(handoffs_sorted),
            "holdout_count": len(holdout),
            "min_holdout": min_holdout,
        }, 2
    cutoff_ts = handoffs_sorted[cut_idx]["ts_utc"]
    train_transfers = [
        t for t in sorted(transfers, key=lambda r: r["ts_utc"])
        if (t.get("ts_end_utc") or t["ts_utc"]) < cutoff_ts
    ]
    try:
        links = PairwiseLinkTable.fit(train_transfers)
    except ValueError as exc:
        return {"status": "INSUFFICIENT_DATA", "reason": "no_valid_training_transfers", "detail": str(exc)}, 2

    def _wrap(name: str) -> Scorer:
        if name == "direct_locality" and min_transfer_bytes > 0:
            return lambda h, t, l: score_direct_locality(h, t, l, min_transfer_bytes=min_transfer_bytes)
        return SCORERS[name]

    report = evaluate_holdout(holdout, links, _wrap(baseline_name), _wrap(candidate_name))
    report.update({"cutoff_ts": cutoff_ts, "train_transfers_used": len(train_transfers),
                   "baseline": baseline_name, "candidate": candidate_name,
                   "min_transfer_bytes": min_transfer_bytes})
    if report.get("status") == "INSUFFICIENT_DATA" or report["holdout_verified_handoffs"] < min_holdout:
        report["status"] = "INSUFFICIENT_DATA"
        return report, 2
    ok = report["verified_ok_rate"]
    passed = (
        ok["candidate"] >= ok["baseline"]
        and report["decision_flip_rate"] >= 0.10
        and (report["time_reduction_pct"] >= 10.0 or report["bytes_reduction_pct"] >= 25.0)
        and report["p95_time_s"]["candidate"] <= report["p95_time_s"]["baseline"] * 1.05
    )
    report["verdict"] = f"ADOPT_{candidate_name.upper()}" if passed else f"KEEP_{baseline_name.upper()}"
    return report, (0 if passed else 1)


def main() -> int:
    ap = argparse.ArgumentParser(description="Chronological replay harness for mesh placement")
    ap.add_argument("--transfers", type=Path)
    ap.add_argument("--handoffs", type=Path)
    ap.add_argument("--train-frac", type=float, default=0.60)
    ap.add_argument("--min-holdout", type=int, default=15)
    ap.add_argument("--baseline", choices=sorted(SCORERS), default="availability_only")
    ap.add_argument("--candidate", choices=sorted(SCORERS), default="direct_locality")
    ap.add_argument("--min-transfer-bytes", type=int, default=0)
    ap.add_argument("--record-transfer", nargs=4, metavar=("SRC", "DST", "BYTES", "DURATION_S"))
    args = ap.parse_args()
    if args.record_transfer:
        src, dst, raw_b, raw_d = args.record_transfer
        out_path = args.transfers or Path("var/transfers.jsonl")
        rec = record_transfer_event(out_path, src=src, dst=dst, bytes_sent=int(raw_b), duration_s=float(raw_d))
        print(json.dumps({"ok": True, "path": str(out_path), "record": rec}, sort_keys=True))
        return 0
    if args.transfers is None or args.handoffs is None:
        ap.error("Provide --transfers and --handoffs, or pass --record-transfer.")
    report, rc = run_replay(
        load_jsonl(args.transfers), load_jsonl(args.handoffs),
        train_frac=args.train_frac, min_holdout=args.min_holdout,
        baseline_name=args.baseline, candidate_name=args.candidate,
        min_transfer_bytes=args.min_transfer_bytes,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return rc


if __name__ == "__main__":
    sys.exit(main())
