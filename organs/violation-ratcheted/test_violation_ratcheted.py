#!/usr/bin/env python3
"""Tests for organs/violation-ratcheted/violation_ratchet.py."""
from __future__ import annotations

import json
from pathlib import Path

from violation_ratchet import cmd_baseline_update, cmd_check, cmd_prune, main, save_baseline


def test_ratchet_freezes_legacy_and_blocks_new_violation(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    bad = repo / "legacy.py"
    bad.write_text("try:\n    x = 1\nexcept Exception:\n    pass\n", encoding="utf-8")
    baseline = tmp_path / "baseline.json"

    # Unbaselined violation fails check.
    assert cmd_check(repo, baseline)["exit_code"] == 1

    # Explicit baseline freezes it cleanly.
    up = cmd_baseline_update(repo, baseline, by="operator", note="freeze debt")
    assert up["added"] == 1
    assert cmd_check(repo, baseline)["exit_code"] == 0

    # New violation in another file fails immediately.
    (repo / "fresh.py").write_text('p = "/home/alice/secret"\n', encoding="utf-8")  # release-gate: allow[PERSONAL_PATH] reason=synthetic-unit-test-fixture
    res = cmd_check(repo, baseline)
    assert res["exit_code"] == 1
    assert res["new"] == 1


def test_prune_reaps_fixed_scanner_debt_and_preserves_external_claims(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    bad = repo / "legacy.py"
    bad.write_text("try:\n    x = 1\nexcept Exception:\n    pass\n", encoding="utf-8")
    baseline = tmp_path / "baseline.json"

    cmd_baseline_update(repo, baseline, by="operator", note="seed")
    claims = json.loads(baseline.read_text(encoding="utf-8"))["claims"]
    claims["ext_001"] = {"rule": "EXTERNAL-PROSE-RULE", "path": "docs/x.md", "detail": "external"}
    save_baseline(baseline, claims, by="operator", note="add external claim")

    # Fix legacy violation and prune.
    bad.write_text("def clean():\n    return 1\n", encoding="utf-8")
    pruned = cmd_prune(repo, baseline, by="operator", note="cleanup")
    assert pruned["pruned"] == 1
    assert pruned["preserved_external"] == 1
    assert pruned["remaining"] == 1


def test_bare_baseline_update_never_mutates(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "x.py").write_text("try:\n    1\nexcept Exception:\n    pass\n", encoding="utf-8")
    baseline = tmp_path / "baseline.json"

    rc = main(["--root", str(repo), "--baseline", str(baseline), "baseline-update"])
    assert rc == 0
    assert not baseline.exists()
