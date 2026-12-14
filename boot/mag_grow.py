#!/usr/bin/env python3
"""mag_grow.py - Hermes-inspired probe -> dry-run -> apply -> doctor builder.

Allows a machine (or user-authorized LLM holding babelfish.png) to probe
local hardware/tools, synthesize a versioned SIGMA-OS/MAG spec, preview exact
changes in dry-run mode (Article 7: never auto-installs silently), materialize
profiles/configs idempotently with SHA-256 sealing, and run doctor checks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import stat
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

CONFIG_VERSION = 1
PROVIDER_ENV_NAMES = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "DEEPSEEK_API_KEY",
    "OPENROUTER_API_KEY",
    "XAI_API_KEY",
    "GROQ_API_KEY",
)
AOS_ORGANS = ("aos-bridge", "config-sealed", "duplicate-service-gate", "quota-paced", "babelfish-protocol")
FLEET_ORGANS = AOS_ORGANS + (
    "consent-gated-join",
    "cost-priced",
    "dispatch-exactly-once",
    "fleet-visible",
    "merkle-chained-memory",
    "retention-bounded",
    "thermal-decay-guard",
    "violation-ratcheted",
    "closed-harvest-loop",
    "immune-monitored",
)


def _sha256_lf(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _probe_ollama(url: str, http_get: Callable[[str], bytes] | None = None) -> list[str]:
    try:
        if http_get is not None:
            raw = http_get(url)
        else:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                raw = resp.read()
        data = json.loads(raw.decode("utf-8", errors="replace"))
        models = [str(m.get("name", "")).strip() for m in data.get("models", []) if isinstance(m, dict)]
        return [m for m in models if m]
    except Exception:  # noqa: BLE001 - fail-soft probe when Ollama is absent
        return []


def probe_machine(
    *,
    repo_root: Path | None = None,
    ollama_url: str = "http://127.0.0.1:11434/api/tags",
    http_get: Callable[[str], bytes] | None = None,
    env: Mapping[str, str] | None = None,
    aos_profiles_dir: Path | None = None,
) -> dict[str, Any]:
    """Read-only hardware, binary, Ollama, env-key-NAME, and AOS workspace probe."""
    env_map = os.environ if env is None else env
    bins = {b: bool(shutil.which(b)) for b in ("git", "docker", "bash", "ollama")}
    key_names = [name for name in PROVIDER_ENV_NAMES if bool(str(env_map.get(name, "")).strip())]
    ollama_models = _probe_ollama(ollama_url, http_get=http_get)
    aos_count = 0
    if aos_profiles_dir and aos_profiles_dir.is_dir():
        aos_count = sum(1 for p in aos_profiles_dir.glob("*.md") if p.is_file())
    return {
        "os": platform.system(),
        "python_version": platform.python_version(),
        "binaries": bins,
        "ollama_models": ollama_models,
        "env_key_names": key_names,
        "aos_profiles_dir": str(aos_profiles_dir) if aos_profiles_dir and aos_profiles_dir.is_dir() else None,
        "aos_profiles_count": aos_count,
        "repo_detected": bool(repo_root and (repo_root / "organs").is_dir()),
    }


def synthesize_spec(
    probe: Mapping[str, Any],
    *,
    mode: str = "auto",
    aos_profiles_dir: str | None = None,
    private_dirs: Iterable[str] = (),
) -> dict[str, Any]:
    """Build a versioned starter spec from machine probe results."""
    aos_dir = aos_profiles_dir or probe.get("aos_profiles_dir")
    resolved_mode = ("aos-guardrails" if aos_dir else "sovereign-fleet") if mode == "auto" else mode
    organs = list(AOS_ORGANS if resolved_mode == "aos-guardrails" else FLEET_ORGANS)
    ollama_models = list(probe.get("ollama_models", []))
    local_default = ollama_models[0] if ollama_models else "qwen2.5-coder:7b"
    env_keys = list(probe.get("env_key_names", [])) or ["OPENROUTER_API_KEY"]

    return {
        "_config_version": CONFIG_VERSION,
        "mode": resolved_mode,
        "organs": organs,
        "env_key_names": env_keys,
        "aos_profiles_dir": aos_dir,
        "private_dirs": [str(d) for d in private_dirs],
        "profiles": {
            "offline-local": {
                "backend": "ollama",
                "base_url": "http://127.0.0.1:11434/v1",
                "model": local_default,
                "free_local": True,
            },
            "router": {
                "order": ["offline-local", "free-remote", "paid-specialist"],
                "cap_enforce_default": False,
                "tripwires_pct": [50, 80, 95],
            },
        },
    }


def apply_spec(
    spec: Mapping[str, Any],
    home_dir: Path,
    *,
    dry_run: bool = True,
    by: str = "owner",
) -> dict[str, Any]:
    """Preview (dry_run=True) or idempotently apply spec into home_dir."""
    cfg_path = home_dir / "config.json"
    profiles = spec.get("profiles", {})
    planned = [
        str(cfg_path),
        str(home_dir / ".env.example"),
        str(home_dir / ".config_seal.json"),
        *[str(home_dir / "profiles" / str(name) / "profile.json") for name in sorted(profiles)],
    ]
    if dry_run:
        return {
            "status": "dry_run",
            "applied": False,
            "home": str(home_dir),
            "planned_files": planned,
        }

    home_dir.mkdir(parents=True, exist_ok=True)
    (home_dir / "state").mkdir(exist_ok=True)
    (home_dir / "memory").mkdir(exist_ok=True)

    prior_custom: dict[str, Any] = {}
    if cfg_path.is_file():
        old = json.loads(cfg_path.read_text(encoding="utf-8"))
        if isinstance(old, dict) and isinstance(old.get("custom"), dict):
            prior_custom = old["custom"]

    cfg_payload = {
        "_config_version": int(spec.get("_config_version", CONFIG_VERSION)),
        "mode": spec.get("mode", "sovereign-fleet"),
        "organs": list(spec.get("organs", [])),
        "aos_profiles_dir": spec.get("aos_profiles_dir"),
        "private_dirs": list(spec.get("private_dirs", [])),
        "custom": prior_custom,
    }
    cfg_path.write_text(json.dumps(cfg_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    tracked_paths: list[Path] = [cfg_path]
    for name, pdata in sorted(profiles.items()):
        pfile = home_dir / "profiles" / str(name) / "profile.json"
        pfile.parent.mkdir(parents=True, exist_ok=True)
        pfile.write_text(json.dumps(pdata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tracked_paths.append(pfile)

    env_ex = home_dir / ".env.example"
    env_lines = ["# API key env var names only (keep real secrets in .env; never commit)"]
    env_lines.extend(f"{k}=" for k in spec.get("env_key_names", []))
    env_ex.write_text("\n".join(env_lines) + "\n", encoding="utf-8")

    seal = {
        "schema": "config_seal.v2",
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "by": by.strip() or "owner",
        "note": f"mag_grow v{cfg_payload['_config_version']}",
        "files": {p.relative_to(home_dir).as_posix(): _sha256_lf(p) for p in sorted(tracked_paths)},
    }
    (home_dir / ".config_seal.json").write_text(json.dumps(seal, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return {
        "status": "applied",
        "applied": True,
        "home": str(home_dir),
        "config_version": cfg_payload["_config_version"],
        "sealed_files": len(seal["files"]),
    }


def run_doctor(
    home_dir: Path,
    *,
    repo_root: Path | None = None,
    private_dirs: Iterable[Path] = (),
) -> dict[str, Any]:
    """Verify home_dir config schema, normalized config seal, organs, and POSIX perms."""
    issues: list[str] = []
    cfg_path = home_dir / "config.json"
    seal_path = home_dir / ".config_seal.json"

    if not cfg_path.is_file():
        return {"status": "fail", "exit_code": 1, "issues": ["missing config.json"]}
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if int(cfg.get("_config_version", 0)) < 1:
        issues.append("invalid _config_version in config.json")

    if not seal_path.is_file():
        issues.append("missing .config_seal.json")
    else:
        sealed = json.loads(seal_path.read_text(encoding="utf-8")).get("files", {})
        for rel, exp_hash in sorted(sealed.items()):
            target = home_dir / rel
            if not target.is_file():
                issues.append(f"sealed file missing: {rel}")
            elif _sha256_lf(target) != exp_hash:
                issues.append(f"seal mismatch: {rel}")

    if repo_root and (repo_root / "organs").is_dir():
        for org in cfg.get("organs", []):
            if not (repo_root / "organs" / str(org)).is_dir():
                issues.append(f"missing organ in repo: {org}")

    if os.name != "nt":
        for pdir in private_dirs:
            if pdir.is_dir():
                mode = stat.S_IMODE(pdir.stat().st_mode)
                if mode & 0o077:
                    issues.append(f"unsafe group/world permissions ({oct(mode)}) on {pdir}; want chmod 700")

    return {
        "status": "fail" if issues else "pass",
        "exit_code": 1 if issues else 0,
        "home": str(home_dir),
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mag-grow", description="Hermes-style probe/dry-run/apply/doctor setup engine.")
    ap.add_argument("--probe", action="store_true", help="Run read-only machine probe.")
    ap.add_argument("--init-spec", type=Path, help="Probe machine and write starter spec JSON.")
    ap.add_argument("--spec", type=Path, help="Spec JSON path for --dry-run / --apply.")
    ap.add_argument("--home", type=Path, default=Path.home() / ".sigma-mag", help="Target home directory.")
    ap.add_argument("--aos-profiles", type=Path, help="Optional existing AOS bot profiles dir.")
    ap.add_argument("--mode", choices=["auto", "aos-guardrails", "sovereign-fleet"], default="auto")
    ap.add_argument("--private-dir", action="append", default=[], help="Private dir requiring strict OS permissions.")
    ap.add_argument("--dry-run", action="store_true", help="Preview plan without writing files (default).")
    ap.add_argument("--apply", action="store_true", help="Materialize spec into --home.")
    ap.add_argument("--by", default="owner", help="Operator name recorded in config seal.")
    ap.add_argument("--doctor", action="store_true", help="Verify config seal, organs, and permissions.")
    ap.add_argument("--repo", type=Path, default=None, help="Optional sigma-os repo root.")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args(argv)

    repo = args.repo.resolve() if args.repo else None
    if args.probe:
        res = probe_machine(repo_root=repo, aos_profiles_dir=args.aos_profiles)
        print(json.dumps(res, indent=2))
        return 0

    if args.init_spec:
        probe = probe_machine(repo_root=repo, aos_profiles_dir=args.aos_profiles)
        spec = synthesize_spec(probe, mode=args.mode, aos_profiles_dir=str(args.aos_profiles) if args.aos_profiles else None, private_dirs=args.private_dir)
        args.init_spec.parent.mkdir(parents=True, exist_ok=True)
        args.init_spec.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "wrote_spec", "path": str(args.init_spec), "mode": spec["mode"]}, indent=2))
        return 0

    if args.spec:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        res = apply_spec(spec, args.home.resolve(), dry_run=not args.apply, by=args.by)
        print(json.dumps(res, indent=2))
        return 0

    if args.doctor:
        pdirs = [Path(p) for p in args.private_dir]
        res = run_doctor(args.home.resolve(), repo_root=repo, private_dirs=pdirs)
        print(json.dumps(res, indent=2) if args.as_json else f"DOCTOR {res['status'].upper()}: issues={len(res['issues'])}")
        return int(res["exit_code"])

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
