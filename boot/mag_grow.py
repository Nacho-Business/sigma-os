#!/usr/bin/env python3
"""mag_grow.py - Hermes-inspired probe -> dry-run -> apply -> doctor builder.

Allows a machine (or user-authorized LLM holding babelfish.png) to probe
local hardware/tools, synthesize a versioned SIGMA-OS/MAG spec, preview exact
planned actions in dry-run mode (Article 7: never auto-installs silently),
materialize profiles/configs safely without clobbering existing profiles,
seal all generated files (config.json, .env.example, profiles/*), and run doctor.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

CONFIG_VERSION = 1
PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
PROVIDER_ENV_NAMES = (
    "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY",
    "DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY", "GROQ_API_KEY",
)
AOS_ORGANS = ("aos-bridge", "config-sealed", "duplicate-service-gate", "quota-paced", "babelfish-protocol")
FLEET_ORGANS = AOS_ORGANS + (
    "consent-gated-join", "cost-priced", "dispatch-exactly-once", "fleet-visible",
    "merkle-chained-memory", "retention-bounded", "thermal-decay-guard",
    "violation-ratcheted", "closed-harvest-loop", "immune-monitored",
)


def _sha256_lf(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _safe_profile_path(home_dir: Path, raw_name: Any) -> tuple[str, Path]:
    """Validate profile name and enforce strict containment under home_dir/profiles."""
    name = str(raw_name)
    if not PROFILE_NAME_RE.fullmatch(name):
        raise ValueError(f"invalid profile name {name!r}: must match {PROFILE_NAME_RE.pattern}")
    home_resolved = home_dir.resolve()
    profiles_dir = home_dir / "profiles"
    if profiles_dir.is_symlink():
        raise ValueError("profiles directory must not be a symlink")
    profiles_root = profiles_dir.resolve()
    if not profiles_root.is_relative_to(home_resolved):
        raise ValueError("profiles root escapes home_dir")
    pdir = profiles_dir / name
    if pdir.is_symlink():
        raise ValueError(f"profile directory symlink rejected: {name}")
    pfile = pdir / "profile.json"
    if pfile.is_symlink():
        raise ValueError(f"profile file symlink rejected: {name}/profile.json")
    resolved = pfile.resolve()
    if not resolved.is_relative_to(profiles_root):
        raise ValueError(f"profile path escapes profiles root: {name}")
    return name, pfile


def _probe_ollama(url: str, http_get: Callable[[str], bytes] | None = None) -> list[str]:
    try:
        raw = http_get(url) if http_get is not None else urllib.request.urlopen(url, timeout=2.0).read()
        data = json.loads(raw.decode("utf-8", errors="replace"))
        return [str(m.get("name", "")).strip() for m in data.get("models", []) if isinstance(m, dict) and str(m.get("name", "")).strip()]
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
    aos_count = sum(1 for p in aos_profiles_dir.glob("*.md") if p.is_file()) if aos_profiles_dir and aos_profiles_dir.is_dir() else 0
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
            "offline-local": {"backend": "ollama", "base_url": "http://127.0.0.1:11434/v1", "model": local_default, "free_local": True},
            "router": {"order": ["offline-local", "free-remote", "paid-specialist"], "cap_enforce_default": False, "tripwires_pct": [50, 80, 95]},
        },
    }


def apply_spec(
    spec: Mapping[str, Any],
    home_dir: Path,
    *,
    dry_run: bool = True,
    overwrite_profiles: bool = False,
    by: str = "owner",
) -> dict[str, Any]:
    """Preview (dry_run=True) or idempotently apply spec into home_dir."""
    profiles = spec.get("profiles", {})
    if not isinstance(profiles, Mapping):
        raise ValueError("spec 'profiles' must be a mapping")
    validated_profiles = [(_safe_profile_path(home_dir, k), v) for k, v in sorted(profiles.items(), key=lambda kv: str(kv[0]))]

    cfg_path = home_dir / "config.json"
    env_ex = home_dir / ".env.example"
    seal_path = home_dir / ".config_seal.json"

    planned_actions: list[dict[str, str]] = [
        {"path": "config.json", "action": "update" if cfg_path.is_file() else "create", "class": "sealed"},
        {"path": ".env.example", "action": "update" if env_ex.is_file() else "create", "class": "sealed"},
        {"path": ".config_seal.json", "action": "update" if seal_path.is_file() else "create", "class": "generated"},
        {"path": ".env", "action": "untouched", "class": "protected"},
        {"path": "memory/", "action": "untouched", "class": "protected"},
    ]
    for (name, pfile), _pdata in validated_profiles:
        rel = f"profiles/{name}/profile.json"
        if pfile.is_file() and not overwrite_profiles:
            planned_actions.append({"path": rel, "action": "skip_existing", "class": "sealed"})
        else:
            planned_actions.append({"path": rel, "action": "update" if pfile.is_file() else "create", "class": "sealed"})

    if dry_run:
        return {
            "status": "dry_run",
            "applied": False,
            "home": str(home_dir),
            "overwrite_profiles": overwrite_profiles,
            "planned_files": [str(home_dir / a["path"]) for a in planned_actions if a["class"] != "protected"],
            "planned_actions": planned_actions,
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

    env_lines = ["# API key env var names only (keep real secrets in .env; never commit)"]
    env_lines.extend(f"{k}=" for k in spec.get("env_key_names", []))
    env_ex.write_text("\n".join(env_lines) + "\n", encoding="utf-8")

    tracked_paths: list[Path] = [cfg_path, env_ex]
    skipped_existing: list[str] = []
    for (name, pfile), pdata in validated_profiles:
        if pfile.is_file() and not overwrite_profiles:
            skipped_existing.append(f"profiles/{name}/profile.json")
            tracked_paths.append(pfile)
            continue
        pfile.parent.mkdir(parents=True, exist_ok=True)
        pfile.write_text(json.dumps(pdata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tracked_paths.append(pfile)

    seal = {
        "schema": "config_seal.v2",
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "by": by.strip() or "owner",
        "note": f"mag_grow v{cfg_payload['_config_version']}",
        "files": {p.relative_to(home_dir).as_posix(): _sha256_lf(p) for p in sorted(tracked_paths)},
    }
    seal_path.write_text(json.dumps(seal, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return {
        "status": "applied",
        "applied": True,
        "home": str(home_dir),
        "config_version": cfg_payload["_config_version"],
        "sealed_files": len(seal["files"]),
        "skipped_existing": skipped_existing,
    }


def _discover_sealable_config_files(home_dir: Path) -> set[str]:
    found: set[str] = set()
    for name in ("config.json", ".env.example"):
        if (home_dir / name).is_file():
            found.add(name)
    prof_root = home_dir / "profiles"
    if prof_root.is_dir():
        for p in prof_root.rglob("*"):
            if p.is_file():
                found.add(p.relative_to(home_dir).as_posix())
    return found


def run_doctor(
    home_dir: Path,
    *,
    repo_root: Path | None = None,
    private_dirs: Iterable[Path] = (),
) -> dict[str, Any]:
    """Verify config schema, seal (missing/modified/unsealed), organs, and POSIX perms."""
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
        for extra in sorted(_discover_sealable_config_files(home_dir) - set(sealed)):
            issues.append(f"unsealed extra file: {extra}")

    if repo_root and (repo_root / "organs").is_dir():
        for org in cfg.get("organs", []):
            if not (repo_root / "organs" / str(org)).is_dir():
                issues.append(f"missing organ in repo: {org}")

    merged_private = {Path(str(p)) for p in cfg.get("private_dirs", [])} | {Path(p) for p in private_dirs}
    if os.name != "nt":
        for pdir in sorted(merged_private):
            if pdir.is_dir():
                mode = stat.S_IMODE(pdir.stat().st_mode)
                if mode & 0o077:
                    issues.append(f"unsafe group/world permissions ({oct(mode)}) on {pdir}; want chmod 700")

    return {"status": "fail" if issues else "pass", "exit_code": 1 if issues else 0, "home": str(home_dir), "issues": issues}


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
    ap.add_argument("--force-overwrite", action="store_true", help="Allow overwriting existing profile files.")
    ap.add_argument("--by", default="owner", help="Operator name recorded in config seal.")
    ap.add_argument("--doctor", action="store_true", help="Verify config seal, organs, and permissions.")
    ap.add_argument("--repo", type=Path, default=None, help="Optional sigma-os repo root.")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args(argv)

    repo = args.repo.resolve() if args.repo else None
    if args.probe:
        print(json.dumps(probe_machine(repo_root=repo, aos_profiles_dir=args.aos_profiles), indent=2))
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
        try:
            res = apply_spec(spec, args.home.resolve(), dry_run=not args.apply, overwrite_profiles=args.force_overwrite, by=args.by)
        except ValueError as exc:
            print(json.dumps({"status": "error", "exit_code": 2, "reason": str(exc)}, indent=2))
            return 2
        print(json.dumps(res, indent=2))
        return 0
    if args.doctor:
        res = run_doctor(args.home.resolve(), repo_root=repo, private_dirs=[Path(p) for p in args.private_dir])
        print(json.dumps(res, indent=2) if args.as_json else f"DOCTOR {res['status'].upper()}: issues={len(res['issues'])}")
        return int(res["exit_code"])
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
