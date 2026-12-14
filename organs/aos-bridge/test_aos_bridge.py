#!/usr/bin/env python3
"""Tests for organs/aos-bridge/profile_drift_lint.py and public_release_gate.py."""
from __future__ import annotations

import json
from pathlib import Path

from profile_drift_lint import lint_profiles, render_canonical_block
from public_release_gate import run_release_gate


def test_profile_drift_lint_catches_drift_and_allows_declared_override(tmp_path: Path) -> None:
    canon = {
        "rules": [
            "No external action without YES.",
            "Keep secrets out of shareable artifacts.",
            "Never invent; mark [UNKNOWN].",
        ],
        "exempt_profiles": ["Shareable.md"],
        "allowed_overrides": {
            "Auditor.md": {"3": "Not legal advice. Never invent; mark [UNKNOWN]."},
        },
    }
    pdir = tmp_path / "profiles"
    pdir.mkdir()
    block = render_canonical_block(canon)
    (pdir / "Hub.md").write_text("# Hub\n" + block, encoding="utf-8")
    (pdir / "Shareable.md").write_text("# Standalone shareable\n", encoding="utf-8")
    (pdir / "Auditor.md").write_text(
        "# Auditor\n1. No external action without YES.\n"
        "2. Keep secrets out of shareable artifacts.\n"
        "3. Not legal advice. Never invent; mark [UNKNOWN].\n",
        encoding="utf-8",
    )

    clean = lint_profiles(pdir, canon)
    assert clean["exit_code"] == 0 and clean["checked"] == 2

    # Drifted profile (missing rule 3 + modified rule 2).
    (pdir / "Drifted.md").write_text(
        "# Drifted\n1. No external action without YES.\n2. Wrong rule text.\n",
        encoding="utf-8",
    )
    bad = lint_profiles(pdir, canon)
    assert bad["exit_code"] == 1 and bad["drifted_count"] == 1
    assert bad["findings"][0]["missing_rules"] == [3]
    assert bad["findings"][0]["mismatched_rules"][0]["rule"] == 2


def test_public_release_gate_blocks_secrets_paths_private_terms_and_license_conflict(tmp_path: Path) -> None:
    repo = tmp_path / "pub"
    repo.mkdir()
    (repo / "llms.txt").write_text("# Index\n", encoding="utf-8")
    (repo / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (repo / "README.md").write_text("# Demo\nNo license has been selected yet.\n", encoding="utf-8")
    (repo / "leak.py").write_text(
        'TOK = "' + 'ghp_' + '1234567890abcdefghij1234' + '"\n'
        'HOME = "/home/alice/secrets"\n'  # release-gate: allow
        'NOTE = "private_catalog_alpha"\n',
        encoding="utf-8",
    )

    receipt = tmp_path / "review.json"
    receipt.write_text(json.dumps({"verdict": "CLEAR", "commit": "abc123"}), encoding="utf-8")

    res = run_release_gate(
        repo,
        private_terms=["private_catalog_alpha"],
        review_receipt_path=receipt,
        expected_commit="def456",
    )
    assert res["exit_code"] == 1
    rules = {f["rule"] for f in res["findings"]}
    assert {
        "GITHUB_PAT",
        "PERSONAL_PATH",
        "PRIVATE_TERM",
        "LICENSE_CONTRADICTION",
        "REVIEW_COMMIT_MISMATCH",
    }.issubset(rules)

    # Clean state passes 0.
    (repo / "README.md").write_text("# Demo\nLicensed under MIT.\n", encoding="utf-8")
    (repo / "leak.py").write_text("VALUE = 42\n", encoding="utf-8")
    receipt.write_text(json.dumps({"verdict": "CLEAR", "commit": "def456"}), encoding="utf-8")
    ok = run_release_gate(
        repo,
        private_terms=["private_catalog_alpha"],
        review_receipt_path=receipt,
        expected_commit="def456",
    )
    assert ok["exit_code"] == 0 and ok["finding_count"] == 0


def test_public_release_gate_ip_ranges_and_generic_home(tmp_path: Path) -> None:
    repo = tmp_path / "net"
    repo.mkdir()
    (repo / "llms.txt").write_text("# Net\n", encoding="utf-8")
    # RFC 6598 doc subnet 100.64.0.0/24 and generic /home/sigma pass cleanly.
    (repo / "cfg.yaml").write_text("url: http://100.64.0.10:8080\nhome: /home/sigma/app\n", encoding="utf-8")
    assert run_release_gate(repo)["exit_code"] == 0

    # Non-doc Tailscale IP still fails closed.
    (repo / "live.yaml").write_text("url: http://" + "100.96." + "161.76:8080\n", encoding="utf-8")
    bad = run_release_gate(repo)
    assert bad["exit_code"] == 1
    assert any(f["rule"] == "PRIVATE_IP" and f["path"] == "live.yaml" for f in bad["findings"])

