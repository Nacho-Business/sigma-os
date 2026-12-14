#!/usr/bin/env python3
"""Tests for P1-02 fixes in boot/mag_relight_gate.sh."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "boot" / "mag_relight_gate.sh"


def _find_bash() -> str | None:
    if os.name == "nt":
        for cand in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"):
            if os.path.isfile(cand):
                return cand
    return shutil.which("bash")


BASH = _find_bash()


def _bash_path(p: Path) -> str:
    raw = str(p)
    if os.name == "nt" and BASH and "system32" in BASH.lower() and len(raw) >= 3 and raw[1] == ":":
        return f"/mnt/{raw[0].lower()}{raw[2:].replace(chr(92), '/')}"
    return raw


@pytest.mark.skipif(BASH is None, reason="bash not available")
def test_relight_gate_syntax_dry_run_and_pinned_pip(tmp_path: Path) -> None:
    chk = subprocess.run([BASH, "-n", _bash_path(SCRIPT)], capture_output=True, text=True, timeout=60)
    assert chk.returncode == 0, chk.stderr

    # Copy script + minimal sentinel files into isolated temp repo
    repo = tmp_path / "repo"
    (repo / "boot").mkdir(parents=True)
    (repo / "fleet").mkdir(parents=True)
    (repo / "README.md").write_text("# S\n", encoding="utf-8")
    (repo / "LAWS.md").write_text("# L\n", encoding="utf-8")
    (repo / "fleet/providers.yaml").write_text("providers: {}\n", encoding="utf-8")
    target_sh = repo / "boot/mag_relight_gate.sh"
    target_sh.write_bytes(SCRIPT.read_bytes())

    # Default invocation is --dry-run: succeeds with 0 side effects.
    dry = subprocess.run([BASH, _bash_path(target_sh)], capture_output=True, text=True, timeout=60)
    assert dry.returncode == 0, dry.stderr
    assert "DRY-RUN" in dry.stdout
    assert not (repo / ".venv").exists() and not (repo / ".git").exists()

    # Pre-seed empty venv without pip; --apply --install-deps MUST refuse without GET_PIP_SHA256.
    (repo / ".venv/bin").mkdir(parents=True)
    py_stub = repo / ".venv/bin/python"
    py_stub.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    py_stub.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k != "GET_PIP_SHA256"}
    fail = subprocess.run(
        [BASH, _bash_path(target_sh), "--apply", "--install-deps"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert fail.returncode != 0
    assert "GET_PIP_SHA256 is required" in (fail.stdout + fail.stderr)


def test_relight_gate_no_auto_git_commit_or_em_dash() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    for ln in text.splitlines():
        s = ln.strip()
        assert not s.startswith("git add"), f"unexpected git add command: {s}"
        assert not s.startswith("git commit") and not s.startswith("git -c "), f"unexpected git commit: {s}"
    assert "\u2014" not in text and "\u2013" not in text
