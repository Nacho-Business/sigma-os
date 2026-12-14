#!/usr/bin/env python3
"""public_release_gate.py - executable pre-publish gate for open agent repos.

Checks:
  1. Live secret / token / .env shapes
  2. Personal home paths & optional private-lane blocklist terms (e.g. GlobeDesk / IRS)
  3. Documentation consistency: llms.txt presence and LICENSE vs README contradiction
  4. Optional Review CLEAR receipt bound to an exact commit hash
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence

SECRET_PATTERNS = (
    ("PEM_KEY", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("GITHUB_PAT", re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("AWS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GOOGLE_API", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("SLACK_TOKEN", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("BEARER_ASSIGN", re.compile(r"""(?i)\b(?:api_key|secret_key|github_token|access_token)\s*=\s*['"][A-Za-z0-9_./+=-]{20,}['"]""")),
)
PERSONAL_PATH_RE = re.compile(r"""(?:[A-Za-z]:\\Users\\|/home/)[A-Za-z0-9._-]+""")
GENERIC_HOME_PREFIXES = ("/home/sigma", "/home/ubuntu", "/home/user")
TAILSCALE_CGRID_RE = re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b")
NO_LICENSE_RE = re.compile(r"no license has been selected|license selection remains pending", re.IGNORECASE)
SCAN_SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".pytest_cache", "var", "logs", "kintsugi_smoke_shots"}


def _iter_repo_files(root: Path) -> list[Path]:
    out: list[Path] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in SCAN_SKIP_DIRS for part in p.relative_to(root).parts):
            continue
        out.append(p)
    return out


def _load_ignores(ignore_path: Path | None) -> set[tuple[str, str]]:
    if ignore_path is None or not ignore_path.is_file():
        return set()
    data = json.loads(ignore_path.read_text(encoding="utf-8"))
    out: set[tuple[str, str]] = set()
    for row in data.get("allow", []):
        if isinstance(row, dict) and row.get("rule") and row.get("path"):
            out.add((str(row["rule"]), str(row["path"])))
    return out


def run_release_gate(
    repo_root: Path,
    *,
    private_terms: Iterable[str] = (),
    require_llms: bool = True,
    review_receipt_path: Path | None = None,
    expected_commit: str | None = None,
    ignore_file: Path | None = None,
) -> dict[str, Any]:
    """Run all release-safety checks against repo_root and return structured report."""
    findings: list[dict[str, str]] = []
    terms = [t.strip() for t in private_terms if t.strip()]
    resolved_ignore = ignore_file if ignore_file is not None else (repo_root / ".release_gate_ignore.json")
    ignored = _load_ignores(resolved_ignore)

    for path in _iter_repo_files(repo_root):
        rel = path.relative_to(repo_root).as_posix()
        if path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example"):
            findings.append({"rule": "DOTENV_FILE", "path": rel, "detail": "live .env file in repo"})
            continue
        if path.suffix.lower() in {".png", ".jpg", ".ico", ".gif", ".bin", ".zip", ".gz"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for idx, line in enumerate(text.splitlines(), 1):
            if "release-gate: allow" in line:
                continue
            for rule, rx in SECRET_PATTERNS:
                if rx.search(line) and (rule, rel) not in ignored:
                    findings.append({"rule": rule, "path": rel, "detail": f"line {idx}: matched {rule}"})
            for pm in PERSONAL_PATH_RE.finditer(line):
                if pm.group(0).lower() in GENERIC_HOME_PREFIXES:
                    continue
                if ("PERSONAL_PATH", rel) not in ignored:
                    findings.append({"rule": "PERSONAL_PATH", "path": rel, "detail": f"line {idx}: hardcoded home path"})
            for ipm in TAILSCALE_CGRID_RE.finditer(line):
                ip = ipm.group(0)
                if ip.startswith("100.64.0."):
                    continue  # RFC 6598 documentation/example range
                if ("PRIVATE_IP", rel) not in ignored:
                    findings.append({"rule": "PRIVATE_IP", "path": rel, "detail": f"line {idx}: tailscale IPv4"})
            low = line.lower()
            for term in terms:
                if term.lower() in low and ("PRIVATE_TERM", rel) not in ignored:
                    findings.append({"rule": "PRIVATE_TERM", "path": rel, "detail": f"line {idx}: matched {term}"})

    # Docs & license consistency
    if require_llms:
        llms = repo_root / "llms.txt"
        if not llms.is_file() or not llms.read_text(encoding="utf-8", errors="replace").strip():
            findings.append({"rule": "MISSING_LLMS_TXT", "path": "llms.txt", "detail": "missing or empty llms.txt"})

    has_license = (repo_root / "LICENSE").is_file() or (repo_root / "LICENSE.md").is_file()
    readme = repo_root / "README.md"
    if not readme.is_file() and (repo_root / "readme.md").is_file():
        readme = repo_root / "readme.md"
    if has_license and readme.is_file():
        rtxt = readme.read_text(encoding="utf-8", errors="replace")
        if NO_LICENSE_RE.search(rtxt):
            findings.append({
                "rule": "LICENSE_CONTRADICTION",
                "path": readme.name,
                "detail": "README claims no license selected while LICENSE file exists",
            })

    if review_receipt_path is not None:
        if not review_receipt_path.is_file():
            findings.append({"rule": "MISSING_REVIEW", "path": str(review_receipt_path), "detail": "Review receipt missing"})
        else:
            rec = json.loads(review_receipt_path.read_text(encoding="utf-8"))
            if str(rec.get("verdict", "")).upper() != "CLEAR":
                findings.append({"rule": "REVIEW_NOT_CLEAR", "path": review_receipt_path.name, "detail": "verdict != CLEAR"})
            if expected_commit and str(rec.get("commit", "")) != expected_commit:
                findings.append({"rule": "REVIEW_COMMIT_MISMATCH", "path": review_receipt_path.name, "detail": "commit hash mismatch"})

    return {
        "status": "fail" if findings else "pass",
        "exit_code": 1 if findings else 0,
        "finding_count": len(findings),
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="public-release-gate", description="Executable pre-publish safety gate.")
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--blocklist-file", type=Path, help="File of private-lane terms (one per line).")
    ap.add_argument("--no-require-llms", action="store_true")
    ap.add_argument("--review-receipt", type=Path)
    ap.add_argument("--expected-commit", default="")
    ap.add_argument("--ignore-file", type=Path, help="Optional JSON baseline of legacy (rule, path) entries.")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args(argv)

    terms: list[str] = []
    if args.blocklist_file and args.blocklist_file.is_file():
        terms = [
            ln.strip()
            for ln in args.blocklist_file.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]

    res = run_release_gate(
        args.root.resolve(),
        private_terms=terms,
        require_llms=not args.no_require_llms,
        review_receipt_path=args.review_receipt.resolve() if args.review_receipt else None,
        expected_commit=args.expected_commit or None,
        ignore_file=args.ignore_file.resolve() if args.ignore_file else None,
    )
    if args.as_json:
        print(json.dumps(res, indent=2))
    else:
        print(f"RELEASE-GATE {res['status'].upper()}: findings={res['finding_count']}")
        for item in res["findings"]:
            print(f"  {item['rule']}: {item['path']} ({item['detail']})")
    return int(res["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
