#!/usr/bin/env python3
"""violation_ratchet.py - fingerprint-ratcheted code quality and hygiene gate.

Debt already registered in a baseline JSON stays tracked while every new
violation fails `check`. Fixed scanner-domain violations leave via `prune`;
external-namespace claims (outside SCANNER_RULES) are never pruned silently.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

SCANNER_RULES = {"SILENT-EXCEPT-PASS", "ABS-HOME-PATH", "OVERSIZE-PY"}
HOME_PATH_RE = re.compile(r"""(?:[A-Za-z]:\\Users\\|/home/)[A-Za-z0-9._-]+""")


def _fingerprint(rule: str, rel_path: str, detail: str) -> str:
    raw = f"{rule}|{rel_path}|{detail}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def scan_file(path: Path, root: Path, *, max_lines: int = 400) -> list[dict[str, str]]:
    """Scan a single file under root and return normalized findings."""
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    findings: list[dict[str, str]] = []

    if path.suffix == ".py" and len(lines) > max_lines:
        detail = f"lines>{max_lines}"
        findings.append({
            "rule": "OVERSIZE-PY",
            "path": rel,
            "line": "1",
            "detail": detail,
            "fingerprint": _fingerprint("OVERSIZE-PY", rel, detail),
        })

    for idx, line in enumerate(lines, 1):
        if "# ratchet: allow" in line:
            continue
        if HOME_PATH_RE.search(line):
            detail = "hardcoded-user-home-path"
            findings.append({
                "rule": "ABS-HOME-PATH",
                "path": rel,
                "line": str(idx),
                "detail": detail,
                "fingerprint": _fingerprint("ABS-HOME-PATH", rel, f"{idx}:{detail}"),
            })

    if path.suffix == ".py":
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError:
            return findings
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    src_line = lines[node.lineno - 1] if node.lineno <= len(lines) else ""
                    if "# ratchet: allow" in src_line:
                        continue
                    detail = f"except-pass@{node.lineno}"
                    findings.append({
                        "rule": "SILENT-EXCEPT-PASS",
                        "path": rel,
                        "line": str(node.lineno),
                        "detail": detail,
                        "fingerprint": _fingerprint("SILENT-EXCEPT-PASS", rel, detail),
                    })
    return findings


def scan_tree(
    root: Path,
    *,
    exts: Iterable[str] = (".py", ".md", ".sh", ".ps1"),
    max_lines: int = 400,
) -> list[dict[str, str]]:
    """Walk root and return sorted scanner findings."""
    want = {e.lower() for e in exts}
    out: list[dict[str, str]] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in want:
            continue
        if any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(root).parts):
            continue
        out.extend(scan_file(p, root, max_lines=max_lines))
    return out


def load_baseline(baseline_path: Path) -> dict[str, dict[str, str]]:
    if not baseline_path.is_file():
        return {}
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    claims = data.get("claims", {})
    if not isinstance(claims, dict):
        raise ValueError("baseline 'claims' must be a dict")
    return claims


def save_baseline(baseline_path: Path, claims: dict[str, dict[str, str]], *, by: str, note: str) -> None:
    payload = {
        "schema": "violation_ratchet.v1",
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "by": by.strip(),
        "note": note.strip(),
        "claims": claims,
    }
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    baseline_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def cmd_check(root: Path, baseline_path: Path, *, max_lines: int = 400) -> dict[str, object]:
    claims = load_baseline(baseline_path)
    live = scan_tree(root, max_lines=max_lines)
    new_hits = [f for f in live if f["fingerprint"] not in claims]
    fixed_count = sum(
        1
        for fp, meta in claims.items()
        if meta.get("rule") in SCANNER_RULES and fp not in {f["fingerprint"] for f in live}
    )
    return {
        "status": "fail" if new_hits else "pass",
        "exit_code": 1 if new_hits else 0,
        "live": len(live),
        "baselined": len(claims),
        "new": len(new_hits),
        "fixed_pending_prune": fixed_count,
        "new_findings": new_hits,
    }


def cmd_baseline_update(
    root: Path,
    baseline_path: Path,
    *,
    by: str,
    note: str,
    max_lines: int = 400,
) -> dict[str, object]:
    if not by.strip() or not note.strip():
        raise ValueError("--by and --note must be non-empty")
    claims = load_baseline(baseline_path)
    live = scan_tree(root, max_lines=max_lines)
    added = 0
    for f in live:
        if f["fingerprint"] not in claims:
            claims[f["fingerprint"]] = {
                "rule": f["rule"],
                "path": f["path"],
                "detail": f["detail"],
            }
            added += 1
    save_baseline(baseline_path, claims, by=by, note=note)
    return {"status": "updated", "exit_code": 0, "added": added, "total": len(claims)}


def cmd_prune(
    root: Path,
    baseline_path: Path,
    *,
    by: str,
    note: str,
    max_lines: int = 400,
) -> dict[str, object]:
    if not by.strip() or not note.strip():
        raise ValueError("--by and --note must be non-empty")
    claims = load_baseline(baseline_path)
    live_fps = {f["fingerprint"] for f in scan_tree(root, max_lines=max_lines)}
    kept: dict[str, dict[str, str]] = {}
    pruned = 0
    preserved_external = 0
    for fp, meta in claims.items():
        rule = meta.get("rule", "")
        if rule not in SCANNER_RULES:
            kept[fp] = meta
            preserved_external += 1
        elif fp in live_fps:
            kept[fp] = meta
        else:
            pruned += 1
    save_baseline(baseline_path, kept, by=by, note=note)
    return {
        "status": "pruned",
        "exit_code": 0,
        "pruned": pruned,
        "preserved_external": preserved_external,
        "remaining": len(kept),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="violation-ratchet", description="Fingerprint-ratcheted violation gate.")
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--baseline", type=Path, default=Path(".violation_ratchet_baseline.json"))
    ap.add_argument("--max-lines", type=int, default=400)
    ap.add_argument("--json", action="store_true", dest="as_json")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    up = sub.add_parser("baseline-update")
    up.add_argument("--by", default="")
    up.add_argument("--note", default="")
    pr = sub.add_parser("prune")
    pr.add_argument("--by", default="")
    pr.add_argument("--note", default="")

    args = ap.parse_args(argv)
    root = args.root.resolve()
    baseline = args.baseline.resolve()

    if args.cmd == "check":
        res = cmd_check(root, baseline, max_lines=args.max_lines)
        print(json.dumps(res, indent=2) if args.as_json else f"RATCHET {res['status'].upper()}: live={res['live']} new={res['new']}")
        return int(res["exit_code"])

    if not args.by.strip() or not args.note.strip():
        print(f"usage error: {args.cmd} requires explicit --by and --note", file=sys.stderr)
        return 0 if args.cmd == "baseline-update" else 2

    if args.cmd == "baseline-update":
        res = cmd_baseline_update(root, baseline, by=args.by, note=args.note, max_lines=args.max_lines)
    else:
        res = cmd_prune(root, baseline, by=args.by, note=args.note, max_lines=args.max_lines)
    print(json.dumps(res, indent=2) if args.as_json else f"RATCHET {res['status'].upper()}: {res}")
    return int(res["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
