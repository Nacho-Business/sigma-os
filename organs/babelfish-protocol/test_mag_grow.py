#!/usr/bin/env python3
"""Tests for boot/mag_grow.py (Hermes-inspired probe/dry-run/apply/doctor engine)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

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


def test_dry_run_idempotent_apply_and_doctor(tmp_path: Path) -> None:
    home = tmp_path / "sigma_home"
    spec = synthesize_spec({"ollama_models": ["gemma:2b"], "env_key_names": ["DEEPSEEK_API_KEY"]}, mode="sovereign-fleet")

    dry = apply_spec(spec, home, dry_run=True)
    assert dry["applied"] is False
    assert not home.exists()

    res = apply_spec(spec, home, dry_run=False, by="tester")
    assert res["applied"] is True and res["config_version"] == 1
    assert run_doctor(home)["exit_code"] == 0

    # Idempotent re-apply preserves user .env & custom fields without clobbering.
    (home / ".env").write_text("DEEPSEEK_API_KEY=keep-me\n", encoding="utf-8")
    cfg = json.loads((home / "config.json").read_text(encoding="utf-8"))
    cfg["custom"] = {"pinned": True}
    (home / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    apply_spec(spec, home, dry_run=False, by="tester")
    assert (home / ".env").read_text(encoding="utf-8") == "DEEPSEEK_API_KEY=keep-me\n"
    assert json.loads((home / "config.json").read_text(encoding="utf-8"))["custom"] == {"pinned": True}

    # Tampering config fails doctor seal check cleanly.
    (home / "config.json").write_text('{"_config_version": 1, "tampered": true}\n', encoding="utf-8")
    doc = run_doctor(home)
    assert doc["exit_code"] == 1
    assert any("seal mismatch" in msg for msg in doc["issues"])
