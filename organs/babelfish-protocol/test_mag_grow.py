#!/usr/bin/env python3
"""Tests for boot/mag_grow.py (P1-01 path safety & P1-05 apply/doctor semantics)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BOOT_DIR = Path(__file__).resolve().parents[2] / "boot"
if str(BOOT_DIR) not in sys.path:
    sys.path.insert(0, str(BOOT_DIR))

from mag_grow import apply_spec, probe_machine, run_doctor, synthesize_spec  # noqa: E402


def test_probe_masks_secret_values_and_detects_ollama_and_aos(tmp_path: Path) -> None:
    aos_dir = tmp_path / "aos_profiles"
    aos_dir.mkdir()
    (aos_dir / "Hub.md").write_text("# Hub\n", encoding="utf-8")
    fake_ollama = json.dumps({"models": [{"name": "qwen2.5-coder:7b"}, {"name": "gemma:2b"}]}).encode("utf-8")

    probe = probe_machine(
        http_get=lambda _u: fake_ollama,
        env={"OPENROUTER_API_KEY": "sk-or-secret-value-never-print", "PATH": "/usr/bin"},
        aos_profiles_dir=aos_dir,
    )
    assert probe["ollama_models"] == ["qwen2.5-coder:7b", "gemma:2b"]
    assert probe["env_key_names"] == ["OPENROUTER_API_KEY"]
    assert "secret-value" not in json.dumps(probe)
    assert probe["aos_profiles_count"] == 1

    spec = synthesize_spec(probe)
    assert spec["mode"] == "aos-guardrails"
    assert spec["profiles"]["offline-local"]["model"] == "qwen2.5-coder:7b"


def test_profile_path_traversal_and_symlink_escape_rejected(tmp_path: Path) -> None:
    home = tmp_path / "sigma_home"
    for bad_name in ("../escape", "/etc/passwd", "a/b", ".hidden", "C:\\temp", "bad name!"):
        spec = {"profiles": {bad_name: {"model": "x"}}}
        with pytest.raises(ValueError, match="invalid profile name"):
            apply_spec(spec, home, dry_run=True)

    # Symlink escape check (skip only if OS denies symlink creation without admin)
    outside = tmp_path / "outside"
    outside.mkdir()
    (home / "profiles").mkdir(parents=True)
    link = home / "profiles" / "evil"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        return
    with pytest.raises(ValueError, match="symlink rejected"):
        apply_spec({"profiles": {"evil": {"model": "x"}}}, home, dry_run=False)


def test_dry_run_overwrite_protection_sealed_env_example_and_doctor(tmp_path: Path) -> None:
    home = tmp_path / "sigma_home"
    spec = synthesize_spec({"ollama_models": ["gemma:2b"], "env_key_names": ["DEEPSEEK_API_KEY"]}, mode="sovereign-fleet")

    dry = apply_spec(spec, home, dry_run=True)
    assert dry["applied"] is False and not home.exists()
    actions = {a["path"]: a for a in dry["planned_actions"]}
    assert actions[".env"]["class"] == "protected"
    assert actions[".env.example"]["class"] == "sealed"

    res = apply_spec(spec, home, dry_run=False, by="tester")
    assert res["applied"] is True and res["sealed_files"] == 4
    assert run_doctor(home)["exit_code"] == 0

    # Existing profile is NOT silently overwritten unless overwrite_profiles=True.
    prof_path = home / "profiles/offline-local/profile.json"
    prof_path.write_text('{"model": "custom-keep"}\n', encoding="utf-8")
    (home / ".env").write_text("DEEPSEEK_API_KEY=keep-me\n", encoding="utf-8")
    cfg = json.loads((home / "config.json").read_text(encoding="utf-8"))
    cfg["custom"] = {"pinned": True}
    (home / "config.json").write_text(json.dumps(cfg), encoding="utf-8")

    reapply = apply_spec(spec, home, dry_run=False, overwrite_profiles=False, by="tester")
    assert "profiles/offline-local/profile.json" in reapply["skipped_existing"]
    assert json.loads(prof_path.read_text(encoding="utf-8"))["model"] == "custom-keep"
    assert (home / ".env").read_text(encoding="utf-8") == "DEEPSEEK_API_KEY=keep-me\n"
    assert json.loads((home / "config.json").read_text(encoding="utf-8"))["custom"] == {"pinned": True}

    # Explicit overwrite_profiles=True updates profile cleanly.
    apply_spec(spec, home, dry_run=False, overwrite_profiles=True, by="tester")
    assert json.loads(prof_path.read_text(encoding="utf-8"))["model"] == "gemma:2b"
    assert run_doctor(home)["exit_code"] == 0

    # Doctor detects unsealed extra file + modified .env.example.
    (home / "profiles/rogue.json").write_text("{}\n", encoding="utf-8")
    (home / ".env.example").write_text("# modified\n", encoding="utf-8")
    doc = run_doctor(home)
    assert doc["exit_code"] == 1
    assert any("unsealed extra file: profiles/rogue.json" in m for m in doc["issues"])
    assert any("seal mismatch: .env.example" in m for m in doc["issues"])


def test_plan_approval_and_doctor_receipt_binding_and_mismatch_fail_closed(tmp_path: Path) -> None:
    home = tmp_path / "bound_home"
    spec = synthesize_spec({"ollama_models": ["gemma:2b"], "env_key_names": ["DEEPSEEK_API_KEY"]}, mode="sovereign-fleet")

    dry = apply_spec(spec, home, dry_run=True, previous="discover-1")
    assert dry["applied"] is False and not home.exists()
    assert dry["plan_id"].startswith("plan-")
    assert dry["target"] == str(home.resolve())
    assert dry["event"] == {"id": dry["plan_id"], "phase": 8, "previous": "discover-1", "target": str(home.resolve())}

    with pytest.raises(ValueError, match="approved plan mismatch"):
        apply_spec(spec, home, dry_run=False, approved_plan="plan-wrong")
    assert not home.exists()

    changed_spec = json.loads(json.dumps(spec))
    changed_spec["profiles"]["offline-local"]["model"] = "llama3.2:3b"
    with pytest.raises(ValueError, match="approved plan mismatch"):
        apply_spec(changed_spec, home, dry_run=False, approved_plan=dry["plan_id"])
    assert not home.exists()

    applied = apply_spec(spec, home, dry_run=False, approved_plan=dry["plan_id"], by="tester")
    assert applied["applied"] is True and applied["sealed_files"] == 4
    assert applied["plan_id"] == dry["plan_id"]
    assert applied["approval_id"].startswith("approve-")
    assert applied["event"]["phase"] == 5 and applied["event"]["plan"] == dry["plan_id"]
    assert applied["event"]["target"] == dry["target"]

    seal = json.loads((home / ".config_seal.json").read_text(encoding="utf-8"))
    assert seal["onboarding"]["plan_id"] == dry["plan_id"]
    assert seal["onboarding"]["approval_id"] == applied["approval_id"]
    assert seal["onboarding"]["target"] == dry["target"]

    doc_ok = run_doctor(home, expected_plan=dry["plan_id"], expected_approval=applied["approval_id"])
    assert doc_ok["exit_code"] == 0
    assert doc_ok["event"]["phase"] == 7 and doc_ok["event"]["outcome"] == "pass"
    assert doc_ok["event"]["plan"] == dry["plan_id"]
    assert doc_ok["event"]["approval"] == applied["approval_id"]
    assert doc_ok["event"]["target"] == dry["target"]

    doc_bad = run_doctor(home, expected_plan="plan-other")
    assert doc_bad["exit_code"] == 1
    assert any("onboarding plan mismatch" in m for m in doc_bad["issues"])
    assert doc_bad["event"]["outcome"] == "fail"

