#!/usr/bin/env python3
"""Tests for P1-03 & P1-04 fixes in organs/aos-bridge/."""
from __future__ import annotations

import json
from pathlib import Path

from profile_drift_lint import lint_profiles, render_canonical_block
from public_release_gate import load_blocklist_file, run_release_gate


def test_profile_drift_lint_fails_closed_on_empty_missing_duplicate_and_unexpected(tmp_path: Path) -> None:
    canon = {
        "rules": [
            "No external action without YES.",
            "Keep secrets out of shareable artifacts.",
            "Never invent; mark [UNKNOWN].",
        ],
        "expected_profiles": ["Hub.md", "Auditor.md"],
        "exempt_profiles": ["Shareable.md"],
        "allowed_overrides": {
            "Auditor.md": {"3": "Not legal advice. Never invent; mark [UNKNOWN]."},
        },
    }
    pdir = tmp_path / "profiles"
    pdir.mkdir()

    # Empty or wrong directory must fail closed.
    assert lint_profiles(pdir, canon)["exit_code"] == 1
    assert lint_profiles(tmp_path / "nonexistent", canon)["exit_code"] == 1

    block = render_canonical_block(canon)
    (pdir / "Hub.md").write_text("# Hub\n" + block, encoding="utf-8")
    (pdir / "Shareable.md").write_text("# Standalone shareable\n", encoding="utf-8")
    # Missing Auditor.md fails expected_profiles check.
    miss = lint_profiles(pdir, canon)
    assert miss["exit_code"] == 1 and miss["missing_profiles"] == ["Auditor.md"]

    (pdir / "Auditor.md").write_text(
        "# Auditor\n1. No external action without YES.\n"
        "2. Keep secrets out of shareable artifacts.\n"
        "3. Not legal advice. Never invent; mark [UNKNOWN].\n",
        encoding="utf-8",
    )
    clean = lint_profiles(pdir, canon)
    assert clean["exit_code"] == 0 and clean["checked"] == 2
    assert [f["profile"] for f in clean["checked_files"]] == ["Auditor.md", "Hub.md"]

    # Duplicate rule number + unexpected extra rule number fail cleanly.
    (pdir / "Drifted.md").write_text(
        "# Drifted\n1. No external action without YES.\n"
        "1. Duplicate rule 1.\n"
        "2. Keep secrets out of shareable artifacts.\n"
        "9. Unexpected undeclared rule.\n",
        encoding="utf-8",
    )
    bad = lint_profiles(pdir, canon)
    assert bad["exit_code"] == 1 and bad["drifted_count"] == 1
    finding = bad["findings"][0]
    assert finding["missing_rules"] == [3]
    assert finding["duplicate_rules"] == [1]
    assert finding["unexpected_rules"] == [9]


def test_public_release_gate_scoped_exceptions_and_required_blocklist(tmp_path: Path) -> None:
    repo = tmp_path / "pub"
    repo.mkdir()
    (repo / "llms.txt").write_text("# Index\n", encoding="utf-8")
    (repo / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (repo / "README.md").write_text("# Demo\nLicensed under MIT.\n", encoding="utf-8")

    # Narrow allow[PERSONAL_PATH] suppresses ONLY PERSONAL_PATH; GITHUB_PAT on SAME line still fails!
    (repo / "mixed.py").write_text(
        'P = "/home/' + 'alice/x"; T = "' + 'ghp_' + '1234567890abcdefghij1234' + '"  '
        "# release-gate: allow[PERSONAL_PATH] reason=test-path\n",
        encoding="utf-8",
    )
    res = run_release_gate(repo)
    assert res["exit_code"] == 1
    assert [f["rule"] for f in res["findings"]] == ["GITHUB_PAT"]

    # Bare `release-gate: allow` without [RULE] and reason= suppresses NOTHING.
    (repo / "mixed.py").write_text('P = "/home/' + 'alice/x"  # release-gate: allow\n', encoding="utf-8")
    bare = run_release_gate(repo)
    assert bare["exit_code"] == 1 and [f["rule"] for f in bare["findings"]] == ["PERSONAL_PATH"]

    # Scoped exception works cleanly when only PERSONAL_PATH is present.
    (repo / "mixed.py").write_text(
        'P = "/home/' + 'alice/x"  # release-gate: allow[PERSONAL_PATH] reason=synthetic-fixture\n',
        encoding="utf-8",
    )
    assert run_release_gate(repo)["exit_code"] == 0

    # require_blocklist=True fails closed (exit 2) when missing or empty.
    terms, err = load_blocklist_file(tmp_path / "missing_blocklist.txt")
    missing_bl = run_release_gate(repo, private_terms=terms, require_blocklist=True, blocklist_error=err)
    assert missing_bl["exit_code"] == 2
    assert missing_bl["findings"][0]["rule"] == "MISSING_BLOCKLIST"


def test_public_release_gate_blocks_private_terms_license_conflict_and_live_ip(tmp_path: Path) -> None:
    repo = tmp_path / "net"
    repo.mkdir()
    (repo / "llms.txt").write_text("# Net\n", encoding="utf-8")
    (repo / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (repo / "README.md").write_text("# Demo\nNo license has been selected yet.\n", encoding="utf-8")
    (repo / "cfg.yaml").write_text("url: http://100.64.0.10:8080\nhome: /home/sigma/app\n", encoding="utf-8")
    (repo / "live.yaml").write_text("url: http://" + "100.96." + "161.76:8080\nterm: private_" + "catalog_alpha\n", encoding="utf-8")

    receipt = tmp_path / "review.json"
    receipt.write_text(json.dumps({"verdict": "CLEAR", "commit": "abc123"}), encoding="utf-8")
    res = run_release_gate(
        repo,
        private_terms=["private_" + "catalog_alpha"],
        review_receipt_path=receipt,
        expected_commit="def456",
    )
    rules = {f["rule"] for f in res["findings"]}
    assert {"PRIVATE_IP", "PRIVATE_TERM", "LICENSE_CONTRADICTION", "REVIEW_COMMIT_MISMATCH"}.issubset(rules)
