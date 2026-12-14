#!/usr/bin/env python3
"""config_seal.py - checksum-sealed integrity register over configs or profiles.

Every tracked file under a target directory is hashed over CRLF->LF normalized
bytes so seals verify identically on Windows and Linux checkouts. Updating the
seal is an explicit named act (--by + --note), never silent.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

DEFAULT_EXTS = (".json", ".yaml", ".yml")


def sha256_normalized(path: Path) -> str:
    """Hash file contents with CRLF normalized to LF."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def discover_files(
    target_dir: Path,
    exts: Sequence[str],
    seal_path: Path,
    *,
    recursive: bool = False,
) -> list[Path]:
    """Return sorted regular files under target_dir matching exts, excluding seal_path."""
    norm_exts = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in exts}
    seal_resolved = seal_path.resolve()
    it = target_dir.rglob("*") if recursive else target_dir.glob("*")
    files = [
        p
        for p in it
        if p.is_file()
        and p.resolve() != seal_resolved
        and p.suffix.lower() in norm_exts
    ]
    return sorted(files)


def build_register(
    target_dir: Path,
    exts: Sequence[str] = DEFAULT_EXTS,
    seal_path: Path | None = None,
    *,
    recursive: bool = False,
) -> dict[str, str]:
    """Build {relative_posix_path: sha256_hex} register for target_dir."""
    seal = seal_path or (target_dir / ".config_seal.json")
    return {
        p.relative_to(target_dir).as_posix(): sha256_normalized(p)
        for p in discover_files(target_dir, exts, seal, recursive=recursive)
    }


def verify_seal(
    target_dir: Path,
    seal_path: Path,
    exts: Sequence[str] = DEFAULT_EXTS,
    *,
    recursive: bool = False,
    expected_files: Sequence[str] = (),
) -> dict[str, object]:
    """Verify target_dir against seal_path and optional expected_files inventory."""
    if not seal_path.is_file():
        return {
            "status": "error",
            "exit_code": 2,
            "reason": f"seal file not found: {seal_path.name}",
            "sealed": 0,
            "live": 0,
            "modified": [],
            "missing": list(expected_files),
            "unsealed": [],
        }
    try:
        payload = json.loads(seal_path.read_text(encoding="utf-8"))
        sealed = payload.get("files", {})
        if not isinstance(sealed, dict):
            raise ValueError("seal 'files' must be an object")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {
            "status": "error",
            "exit_code": 2,
            "reason": f"unreadable seal: {exc}",
            "sealed": 0,
            "live": 0,
            "modified": [],
            "missing": list(expected_files),
            "unsealed": [],
        }

    live = build_register(target_dir, exts, seal_path, recursive=recursive)
    modified = sorted(k for k, h in live.items() if k in sealed and sealed[k] != h)
    missing = sorted((set(sealed) | set(expected_files)) - set(live))
    unsealed = sorted(k for k in live if k not in sealed)
    drifted = bool(modified or missing or unsealed)
    return {
        "status": "fail" if drifted else "pass",
        "exit_code": 1 if drifted else 0,
        "sealed": len(sealed),
        "live": len(live),
        "modified": modified,
        "missing": missing,
        "unsealed": unsealed,
    }


def update_seal(
    target_dir: Path,
    seal_path: Path,
    by: str,
    note: str,
    exts: Sequence[str] = DEFAULT_EXTS,
    *,
    recursive: bool = False,
) -> dict[str, object]:
    """Write a new named checksum seal for target_dir."""
    if not by.strip() or not note.strip():
        raise ValueError("--by and --note must be non-empty")
    if not target_dir.is_dir():
        return {"status": "error", "exit_code": 2, "reason": f"missing dir: {target_dir}"}

    files = build_register(target_dir, exts, seal_path, recursive=recursive)
    seal = {
        "schema": "config_seal.v2",
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "by": by.strip(),
        "note": note.strip(),
        "exts": sorted(e.lower() if e.startswith(".") else f".{e.lower()}" for e in exts),
        "recursive": bool(recursive),
        "files": files,
    }
    seal_path.parent.mkdir(parents=True, exist_ok=True)
    seal_path.write_text(json.dumps(seal, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "status": "updated",
        "exit_code": 0,
        "count": len(files),
        "seal_path": str(seal_path),
        "by": by.strip(),
        "note": note.strip(),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="config-seal", description="Checksum seal for configs and profiles.")
    ap.add_argument("--dir", type=Path, default=Path("fleet"), help="Directory to seal/verify.")
    ap.add_argument("--seal-file", type=Path, default=None, help="Override seal JSON path.")
    ap.add_argument("--exts", nargs="+", default=list(DEFAULT_EXTS), help="File extensions to include.")
    ap.add_argument("--recursive", action="store_true", help="Include subdirectories.")
    ap.add_argument("--expected-file", action="append", default=[], help="Expected relative file path that must exist.")
    ap.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify", help="Verify files against the seal.")
    up = sub.add_parser("update", help="Re-seal directory with attribution.")
    up.add_argument("--by", required=True, help="Operator or seat performing the seal update.")
    up.add_argument("--note", required=True, help="Reason for the seal update.")

    args = ap.parse_args(argv)
    target_dir = args.dir.resolve()
    seal_path = (args.seal_file or (target_dir / ".config_seal.json")).resolve()

    if args.cmd == "verify":
        res = verify_seal(target_dir, seal_path, args.exts, recursive=args.recursive, expected_files=args.expected_file)
        if args.as_json:
            print(json.dumps(res, indent=2))
        else:
            print(
                f"CONFIG-SEAL {res['status'].upper()}: sealed={res['sealed']} live={res['live']} "
                f"modified={len(res['modified'])} missing={len(res['missing'])} unsealed={len(res['unsealed'])}"
            )
            for tag, items in (("MODIFIED", res["modified"]), ("MISSING", res["missing"]), ("UNSEALED", res["unsealed"])):
                for item in items:  # type: ignore[attr-defined]
                    print(f"  {tag:8s} {item}")
        return int(res["exit_code"])

    try:
        res = update_seal(target_dir, seal_path, args.by, args.note, args.exts, recursive=args.recursive)
    except ValueError as exc:
        print(f"CONFIG-SEAL ERROR: {exc}", file=sys.stderr)
        return 2
    if args.as_json:
        print(json.dumps(res, indent=2))
    else:
        print(f"CONFIG-SEAL UPDATED: {res.get('count', 0)} files sealed by={args.by}")
    return int(res["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
