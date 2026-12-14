#!/usr/bin/env python3
"""public_release_gate.py - defense-in-depth pre-publish gate for open agent repos.

Notice: static pattern scanning is defense-in-depth, not a complete security
boundary. Exceptions require explicit rule scope and reason:
  `# release-gate: allow[RULE_NAME] reason=why`
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable

SECRET_PATTERNS = (
    ("PEM_KEY", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("GITHUB_PAT", re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("AWS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GOOGLE_API", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("SLACK_TOKEN", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("BEARER_ASSIGN", re.compile(r"""(?i)\b(?:api_key|secret_key|github_token|access_token)\s*=\s*['"][A-Za-z0-9_./+=-]{20,}['"]""")),
)
ALLOW_RULE_RE = re.compile(r"release-gate:\s*allow\[([A-Z0-9_]+)\]\s+reason=(\S+)")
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
    return {(str(r["rule"]), str(r["path"])) for r in data.get("allow", []) if isinstance(r, dict) and r.get("rule") and r.get("path")}


def _line_allowed_rules(line: str) -> set[str]:
    return {m.group(1) for m in ALLOW_RULE_RE.finditer(line)}


def load_blocklist_file(blocklist_path: Path | None) -> tuple[list[str], str | None]:
    if blocklist_path is None or not blocklist_path.is_file():
        return [], "missing blocklist file"
    terms = [ln.strip() for ln in blocklist_path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not terms:
        return [], "blocklist file contains zero active terms"
    return terms, None


def run_release_gate(
    repo_root: Path,
    *,
    private_terms: Iterable[str] = (),
    require_llms: bool = True,
    require_blocklist: bool = False,
    blocklist_error: str | None = None,
    blocklist_path: Path | None = None,
    review_receipt_path: Path | None = None,
    expected_commit: str | None = None,
    ignore_file: Path | None = None,
) -> dict[str, Any]:
    """Run defense-in-depth release-safety checks against repo_root."""
    findings: list[dict[str, str]] = []
    terms = [t.strip() for t in private_terms if t.strip()]
    if require_blocklist and (blocklist_error or not terms):
        findings.append({"rule": "MISSING_BLOCKLIST", "path": "blocklist", "detail": blocklist_error or "private-term blocklist is empty"})
        return {"status": "fail", "exit_code": 2, "finding_count": len(findings), "findings": findings}

    resolved_ignore = ignore_file if ignore_file is not None else (repo_root / ".release_gate_ignore.json")
    ignored = _load_ignores(resolved_ignore)
    resolved_bl = blocklist_path.resolve() if blocklist_path is not None else None

    for path in _iter_repo_files(repo_root):
        if resolved_bl is not None and path.resolve() == resolved_bl:
            continue
        rel = path.relative_to(repo_root).as_posix()
        if path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example"):
            findings.append({"rule": "DOTENV_FILE", "path": rel, "detail": "live .env file in repo"})
            continue
        if path.suffix.lower() in {".png", ".jpg", ".ico", ".gif", ".bin", ".zip", ".gz"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for idx, line in enumerate(text.splitlines(), 1):
            line_allows = _line_allowed_rules(line)
            for rule, rx in SECRET_PATTERNS:
                if rule not in line_allows and (rule, rel) not in ignored and rx.search(line):
                    findings.append({"rule": rule, "path": rel, "detail": f"line {idx}: matched {rule}"})
            if "PERSONAL_PATH" not in line_allows and ("PERSONAL_PATH", rel) not in ignored:
                for pm in PERSONAL_PATH_RE.finditer(line):
                    if pm.group(0).lower() not in GENERIC_HOME_PREFIXES:
                        findings.append({"rule": "PERSONAL_PATH", "path": rel, "detail": f"line {idx}: hardcoded home path"})
                        break
            if "PRIVATE_IP" not in line_allows and ("PRIVATE_IP", rel) not in ignored:
                for ipm in TAILSCALE_CGRID_RE.finditer(line):
                    if not ipm.group(0).startswith("100.64.0."):
                        findings.append({"rule": "PRIVATE_IP", "path": rel, "detail": f"line {idx}: tailscale IPv4"})
                        break
            if "PRIVATE_TERM" not in line_allows and ("PRIVATE_TERM", rel) not in ignored:
                low = line.lower()
                for term in terms:
                    if term.lower() in low:
                        findings.append({"rule": "PRIVATE_TERM", "path": rel, "detail": f"line {idx}: matched {term}"})

    if require_llms:
        llms = repo_root / "llms.txt"
        if not llms.is_file() or not llms.read_text(encoding="utf-8", errors="replace").strip():
            findings.append({"rule": "MISSING_LLMS_TXT", "path": "llms.txt", "detail": "missing or empty llms.txt"})

    has_license = (repo_root / "LICENSE").is_file() or (repo_root / "LICENSE.md").is_file()
    readme = repo_root / "README.md" if (repo_root / "README.md").is_file() else repo_root / "readme.md"
    if has_license and readme.is_file() and NO_LICENSE_RE.search(readme.read_text(encoding="utf-8", errors="replace")):
        findings.append({"rule": "LICENSE_CONTRADICTION", "path": readme.name, "detail": "README claims no license selected while LICENSE exists"})

    if review_receipt_path is not None:
        if not review_receipt_path.is_file():
            findings.append({"rule": "MISSING_REVIEW", "path": str(review_receipt_path), "detail": "Review receipt missing"})
        else:
            rec = json.loads(review_receipt_path.read_text(encoding="utf-8"))
            if str(rec.get("verdict", "")).upper() != "CLEAR":
                findings.append({"rule": "REVIEW_NOT_CLEAR", "path": review_receipt_path.name, "detail": "verdict != CLEAR"})
            if expected_commit and str(rec.get("commit", "")) != expected_commit:
                findings.append({"rule": "REVIEW_COMMIT_MISMATCH", "path": review_receipt_path.name, "detail": "commit hash mismatch"})

    return {"status": "fail" if findings else "pass", "exit_code": 1 if findings else 0, "finding_count": len(findings), "findings": findings}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="public-release-gate", description="Executable pre-publish safety gate.")
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--blocklist-file", type=Path, help="File of private-lane terms (one per line).")
    ap.add_argument("--require-blocklist", action="store_true", help="Fail closed (exit 2) if blocklist is missing or empty.")
    ap.add_argument("--no-require-llms", action="store_true")
    ap.add_argument("--review-receipt", type=Path)
    ap.add_argument("--expected-commit", default="")
    ap.add_argument("--ignore-file", type=Path, help="Optional JSON baseline of legacy (rule, path) entries.")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args(argv)

    terms, err = load_blocklist_file(args.blocklist_file.resolve() if args.blocklist_file else None)
    if args.blocklist_file is None and not args.require_blocklist:
        err = None
    res = run_release_gate(
        args.root.resolve(),
        private_terms=terms,
        require_llms=not args.no_require_llms,
        require_blocklist=args.require_blocklist,
        blocklist_error=err,
        blocklist_path=args.blocklist_file.resolve() if args.blocklist_file else None,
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
