#!/usr/bin/env python3
"""duplicate_gate.py - duplicate-daemon & headless single-instance task gate.

Separates passive report-only observations (would_kill) from active scoped
enforcement (kill_targets restricted to --kill-class) and validates scheduled
task definitions for headless + IgnoreNew single-instance execution.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Iterable, Mapping, Sequence

DEFAULT_DUPLICATE_THRESHOLD = 3
DEFAULT_ORPHAN_CPU_SECONDS = 3600.0


def scan_processes(
    rows: Sequence[Mapping[str, object]],
    *,
    duplicate_threshold: int = DEFAULT_DUPLICATE_THRESHOLD,
    orphan_cpu_seconds: float = DEFAULT_ORPHAN_CPU_SECONDS,
    allowed_names: Iterable[str] = (),
) -> list[dict[str, object]]:
    """Detect DUPLICATE_DAEMON and ORPHAN_LONG_CPU process findings."""
    allowed = {a.strip().lower() for a in allowed_names if a.strip()}
    by_cmd: dict[tuple[str, str], list[Mapping[str, object]]] = defaultdict(list)
    findings: list[dict[str, object]] = []

    for row in rows:
        name = str(row.get("name", "")).strip()
        cmd = " ".join(str(row.get("cmdline", "")).split())
        if name.lower() in allowed:
            continue
        if name and cmd:
            by_cmd[(name.lower(), cmd)].append(row)
        cpu = float(row.get("cpu_seconds", 0.0) or 0.0)
        parent_alive = bool(row.get("parent_alive", True))
        if not parent_alive and cpu >= orphan_cpu_seconds:
            findings.append({
                "class": "ORPHAN_LONG_CPU",
                "name": name,
                "pids": [int(row["pid"])] if "pid" in row else [],
                "reason": f"orphan cpu_seconds={cpu:.1f} >= {orphan_cpu_seconds:.1f}",
            })

    for (name_l, cmd), group in sorted(by_cmd.items()):
        if len(group) >= duplicate_threshold:
            pids = sorted(int(r["pid"]) for r in group if "pid" in r)
            # Keep oldest/lowest pid as anchor; target excess copies.
            excess = pids[1:] if len(pids) > 1 else pids
            findings.append({
                "class": "DUPLICATE_DAEMON",
                "name": name_l,
                "cmdline": cmd,
                "count": len(group),
                "pids": excess,
                "reason": f"{len(group)} identical instances (threshold={duplicate_threshold})",
            })
    return findings


def decide_actions(
    findings: Sequence[Mapping[str, object]],
    *,
    kill_classes: Iterable[str] = (),
) -> dict[str, object]:
    """Classify findings into recommended termination targets vs observe-only items.

    Detection and classification only: this module never terminates OS processes itself.
    """
    scoped = {c.strip().upper() for c in kill_classes if c.strip()}
    recommended: list[dict[str, object]] = []
    observe_only: list[dict[str, object]] = []

    for item in findings:
        cls = str(item.get("class", "")).upper()
        entry = dict(item)
        if cls in scoped:
            recommended.append(entry)
        else:
            observe_only.append(entry)

    verdict = "enforce_recommended" if recommended else ("observe" if observe_only else "clean")
    return {
        "mode": "advisory_plan",
        "executes_kill": False,
        "verdict": verdict,
        "kill_classes": sorted(scoped),
        "recommended_terminations": recommended,
        "observe_only": observe_only,
        "kill": recommended,
        "would_kill": observe_only,
        "alert_needed": bool(recommended),
    }


def audit_scheduled_tasks(tasks: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Verify tasks run headless and use IgnoreNew / flock single-instance policy."""
    violations: list[dict[str, object]] = []
    for task in tasks:
        name = str(task.get("name", "<unnamed>"))
        headless = bool(task.get("headless", False))
        multi = str(task.get("multiple_instances", "")).strip()
        has_lock = bool(task.get("singleton_lock", False))
        reasons: list[str] = []
        if not headless:
            reasons.append("not-headless")
        if multi != "IgnoreNew" and not has_lock:
            reasons.append(f"multiple_instances={multi or 'unset'} (want IgnoreNew or lock)")
        if reasons:
            violations.append({"name": name, "reasons": reasons})
    return {
        "status": "fail" if violations else "pass",
        "exit_code": 1 if violations else 0,
        "checked": len(tasks),
        "violations": violations,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="duplicate-gate", description="Duplicate daemon & task audit gate.")
    ap.add_argument("--processes-json", type=Path, help="JSON list of {pid, name, cmdline, cpu_seconds, parent_alive}.")
    ap.add_argument("--tasks-json", type=Path, help="JSON list of {name, headless, multiple_instances, singleton_lock}.")
    ap.add_argument("--kill-class", action="append", default=[], help="Finding class eligible for active kill.")
    ap.add_argument("--allow-name", action="append", default=[], help="Process name exempt from duplicate checks.")
    ap.add_argument("--threshold", type=int, default=DEFAULT_DUPLICATE_THRESHOLD)
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args(argv)

    out: dict[str, object] = {}
    rc = 0
    if args.processes_json:
        rows = json.loads(args.processes_json.read_text(encoding="utf-8"))
        findings = scan_processes(rows, duplicate_threshold=args.threshold, allowed_names=args.allow_name)
        out["processes"] = decide_actions(findings, kill_classes=args.kill_class)
    if args.tasks_json:
        tasks = json.loads(args.tasks_json.read_text(encoding="utf-8"))
        task_res = audit_scheduled_tasks(tasks)
        out["tasks"] = task_res
        if task_res["exit_code"] != 0:
            rc = 1

    if args.as_json:
        print(json.dumps(out, indent=2))
    else:
        print(json.dumps(out))
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
