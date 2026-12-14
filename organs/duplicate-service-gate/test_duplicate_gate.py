#!/usr/bin/env python3
"""Tests for organs/duplicate-service-gate/duplicate_gate.py."""
from __future__ import annotations

import json
from pathlib import Path

from duplicate_gate import audit_scheduled_tasks, decide_actions, main, scan_processes


def test_duplicate_threshold_and_scoped_kill_class() -> None:
    rows = [
        {"pid": 10, "name": "worker.py", "cmdline": "python worker.py --loop"},
        {"pid": 20, "name": "worker.py", "cmdline": "python worker.py --loop"},
        {"pid": 30, "name": "worker.py", "cmdline": "python worker.py --loop"},
        {"pid": 40, "name": "mag-control-plane", "cmdline": "python cp.py"},
        {"pid": 41, "name": "mag-control-plane", "cmdline": "python cp.py"},
        {"pid": 42, "name": "mag-control-plane", "cmdline": "python cp.py"},
        {"pid": 99, "name": "grep", "cmdline": "grep -rn foo", "cpu_seconds": 5000, "parent_alive": False},
    ]
    findings = scan_processes(rows, duplicate_threshold=3, allowed_names=["mag-control-plane"])
    classes = {f["class"] for f in findings}
    assert classes == {"DUPLICATE_DAEMON", "ORPHAN_LONG_CPU"}

    # Only DUPLICATE_DAEMON targeted -> ORPHAN_LONG_CPU remains passive observe_only.
    plan = decide_actions(findings, kill_classes=["DUPLICATE_DAEMON"])
    assert plan["mode"] == "advisory_plan" and plan["executes_kill"] is False
    assert plan["verdict"] == "enforce_recommended"
    assert plan["alert_needed"] is True
    assert [k["class"] for k in plan["recommended_terminations"]] == ["DUPLICATE_DAEMON"]
    assert plan["recommended_terminations"][0]["pids"] == [20, 30]
    assert [w["class"] for w in plan["observe_only"]] == ["ORPHAN_LONG_CPU"]

    # Report-only mode triggers zero alert spam.
    obs = decide_actions(findings, kill_classes=[])
    assert obs["verdict"] == "observe"
    assert obs["alert_needed"] is False


def test_scheduled_tasks_headless_and_ignore_new(tmp_path: Path, capsys) -> None:
    tasks = [
        {"name": "healthy_job", "headless": True, "multiple_instances": "IgnoreNew"},
        {"name": "locked_cron", "headless": True, "singleton_lock": True},
        {"name": "blinking_parallel", "headless": False, "multiple_instances": "Parallel"},
    ]
    res = audit_scheduled_tasks(tasks)
    assert res["exit_code"] == 1
    assert len(res["violations"]) == 1
    assert res["violations"][0]["name"] == "blinking_parallel"
    assert set(res["violations"][0]["reasons"]) == {
        "not-headless",
        "multiple_instances=Parallel (want IgnoreNew or lock)",
    }

    tf = tmp_path / "tasks.json"
    tf.write_text(json.dumps(tasks[:2]), encoding="utf-8")
    assert main(["--tasks-json", str(tf), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["tasks"]["status"] == "pass"
