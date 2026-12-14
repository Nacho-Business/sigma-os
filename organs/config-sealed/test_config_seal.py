#!/usr/bin/env python3
"""Tests for organs/config-sealed/config_seal.py."""
from __future__ import annotations

import json
from pathlib import Path

from config_seal import main, update_seal, verify_seal


def test_update_and_verify_clean_crlf_invariant(tmp_path: Path) -> None:
    cfg = tmp_path / "configs"
    cfg.mkdir()
    sample = cfg / "lanes.yaml"
    sample.write_bytes(b"a: 1\r\nb: 2\r\n")
    seal = cfg / ".config_seal.json"

    up = update_seal(cfg, seal, by="operator", note="initial seal")
    assert up["exit_code"] == 0 and up["count"] == 1

    # Flip CRLF -> LF on disk: normalized sha256 must still pass!
    sample.write_bytes(b"a: 1\nb: 2\n")
    res = verify_seal(cfg, seal)
    assert res["exit_code"] == 0
    assert res["status"] == "pass"


def test_detects_modified_missing_and_unsealed(tmp_path: Path) -> None:
    cfg = tmp_path / "configs"
    cfg.mkdir()
    a = cfg / "a.json"
    b = cfg / "b.yaml"
    a.write_text('{"x": 1}\n', encoding="utf-8")
    b.write_text("y: 2\n", encoding="utf-8")
    seal = cfg / ".config_seal.json"
    assert update_seal(cfg, seal, by="tester", note="baseline")["exit_code"] == 0

    a.write_text('{"x": 99}\n', encoding="utf-8")
    b.unlink()
    (cfg / "c.yml").write_text("z: 3\n", encoding="utf-8")

    res = verify_seal(cfg, seal, expected_files=["required.json"])
    assert res["exit_code"] == 1
    assert res["modified"] == ["a.json"]
    assert res["missing"] == ["b.yaml", "required.json"]
    assert res["unsealed"] == ["c.yml"]


def test_requires_named_attribution_and_handles_missing_seal(tmp_path: Path, capsys) -> None:
    cfg = tmp_path / "configs"
    cfg.mkdir()
    seal = cfg / ".config_seal.json"

    assert main(["--dir", str(cfg), "--seal-file", str(seal), "--json", "verify"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "error"

    rc = main(["--dir", str(cfg), "--seal-file", str(seal), "update", "--by", "  ", "--note", "empty"])
    assert rc == 2
