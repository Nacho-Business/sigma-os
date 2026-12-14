#!/usr/bin/env python3
"""Offline tests for boot/codex_auto_update.py."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

BOOT_DIR = Path(__file__).resolve().parents[2] / "boot"
if str(BOOT_DIR) not in sys.path:
    sys.path.insert(0, str(BOOT_DIR))

from codex_auto_update import build_codex_command, run_auto_update, status_report  # noqa: E402


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, timeout=30)


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    (repo / ".gitignore").write_text("var/\n", encoding="utf-8")
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    (repo / "babelfish.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=tester", "-c", "user.email=t@example.com", "commit", "-m", "init")


def test_command_builder_and_dry_run_and_off_switch(tmp_path: Path) -> None:
    img = tmp_path / "babelfish.png"
    img.write_bytes(b"png")
    cmd = build_codex_command("codex", tmp_path, "fix", model="gpt-5", image_path=img)
    assert cmd[:6] == ["codex", "exec", "--cd", str(tmp_path), "--sandbox", "workspace-write"]
    assert "--ephemeral" in cmd and "--image" in cmd and "--model" in cmd and cmd[-1] == "-"

    dry = run_auto_update(tmp_path, "update docs", dry_run=True)
    assert dry["status"] == "dry_run" and dry["exit_code"] == 0
    assert not (tmp_path / "var").exists()

    (tmp_path / "var").mkdir()
    (tmp_path / "var/codex_auto_update.off").write_text("paused\n", encoding="utf-8")
    paused = run_auto_update(tmp_path, "update docs", dry_run=False)
    assert paused["status"] == "paused" and paused["exit_code"] == 0


def test_worktree_gated_pass_fail_and_no_change(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _init_repo(repo)

    # 1. No-change runner leaves main clean and returns no_change.
    res_nc = run_auto_update(
        repo,
        "noop",
        dry_run=False,
        codex_runner=lambda _c, _wt: (0, "nothing to do"),
        gate_runner=lambda _wt, _py: (True, "ok"),
    )
    assert res_nc["status"] == "no_change" and res_nc["exit_code"] == 0

    # 2. Failing gate aborts without committing on branch or mutating main.
    def _edit_bad(_cmd: list[str], wt: Path) -> tuple[int, str]:
        (wt / "bad.txt").write_text("oops\n", encoding="utf-8")
        return 0, "edited"

    res_fail = run_auto_update(
        repo,
        "bad edit",
        dry_run=False,
        codex_runner=_edit_bad,
        gate_runner=lambda _wt, _py: (False, "RELEASE-GATE: FAIL"),
    )
    assert res_fail["status"] == "gate_failed" and res_fail["exit_code"] == 1
    assert not (repo / "bad.txt").exists()

    # 3. Passing gate commits on isolated branch while leaving main at init.
    def _edit_good(_cmd: list[str], wt: Path) -> tuple[int, str]:
        (wt / "feature.txt").write_text("clean\n", encoding="utf-8")
        return 0, "edited"

    res_ok = run_auto_update(
        repo,
        "add clean feature",
        dry_run=False,
        codex_runner=_edit_good,
        gate_runner=lambda _wt, _py: (True, "all green"),
    )
    assert res_ok["status"] == "passed" and res_ok["exit_code"] == 0 and res_ok["sha"]
    assert not (repo / "feature.txt").exists()
    rep = status_report(repo)
    assert len(rep["recent_receipts"]) == 3
