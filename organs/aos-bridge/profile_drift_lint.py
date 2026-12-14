#!/usr/bin/env python3
"""profile_drift_lint.py - verify multi-bot profiles against one canonical rules file.

Fails closed on zero checked profiles, missing expected_profiles, duplicate
numbered rules, unexpected extra rule numbers, and altered canonical rules.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping

RULE_LINE_RE = re.compile(r"^\s*(\d+)\.\s+(.*\S)\s*$")


def _norm(text: str) -> str:
    return " ".join(text.strip().split()).lower()


def extract_numbered_rules(markdown_text: str) -> tuple[dict[int, str], list[int]]:
    """Parse numbered rules (`1. ...`) and capture any duplicate rule numbers."""
    rules: dict[int, str] = {}
    duplicates: list[int] = []
    for line in markdown_text.splitlines():
        m = RULE_LINE_RE.match(line)
        if m:
            num = int(m.group(1))
            if num in rules:
                if num not in duplicates:
                    duplicates.append(num)
            else:
                rules[num] = m.group(2).strip()
    return rules, sorted(duplicates)


def lint_profiles(
    profiles_dir: Path,
    canonical_spec: Mapping[str, Any],
    *,
    min_profiles: int = 1,
) -> dict[str, Any]:
    """Lint *.md profiles in profiles_dir against canonical_spec with fail-closed checks."""
    if not profiles_dir.is_dir():
        return {
            "status": "fail", "exit_code": 1, "checked": 0,
            "reason": f"profiles_dir does not exist: {profiles_dir}",
            "checked_files": [], "missing_profiles": [], "findings": [],
        }

    raw_rules = canonical_spec.get("rules", [])
    if isinstance(raw_rules, list):
        canonical = {idx + 1: str(r) for idx, r in enumerate(raw_rules)}
    elif isinstance(raw_rules, Mapping):
        canonical = {int(k): str(v) for k, v in raw_rules.items()}
    else:
        raise ValueError("canonical 'rules' must be a list or mapping")

    exempt = {str(x) for x in canonical_spec.get("exempt_profiles", [])}
    overrides = canonical_spec.get("allowed_overrides", {})
    allowed_extra = canonical_spec.get("allowed_extra_rules", {})
    expected_profiles = [str(x) for x in canonical_spec.get("expected_profiles", [])]

    findings: list[dict[str, Any]] = []
    checked_files: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    for md in sorted(profiles_dir.glob("*.md")):
        if md.name in exempt or md.stem in exempt:
            continue
        seen_names.add(md.name)
        seen_names.add(md.stem)
        found, duplicates = extract_numbered_rules(md.read_text(encoding="utf-8", errors="replace"))
        checked_files.append({"profile": md.name, "rule_count": len(found)})

        prof_overrides = overrides.get(md.name) or overrides.get(md.stem) or {}
        prof_extra_raw = allowed_extra.get(md.name) or allowed_extra.get(md.stem) or []
        prof_extra_ok = {int(x) for x in prof_extra_raw}

        missing: list[int] = []
        mismatched: list[dict[str, Any]] = []
        unexpected = sorted(num for num in found if num not in canonical and num not in prof_extra_ok)

        for num, expected in sorted(canonical.items()):
            allow_text = prof_overrides.get(str(num)) if isinstance(prof_overrides, Mapping) else None
            if num not in found:
                missing.append(num)
                continue
            got = found[num]
            if allow_text is not None:
                if _norm(got) != _norm(str(allow_text)):
                    mismatched.append({"rule": num, "expected": str(allow_text), "got": got})
            elif _norm(got) != _norm(expected):
                mismatched.append({"rule": num, "expected": expected, "got": got})

        if missing or mismatched or duplicates or unexpected:
            findings.append({
                "profile": md.name,
                "missing_rules": missing,
                "mismatched_rules": mismatched,
                "duplicate_rules": duplicates,
                "unexpected_rules": unexpected,
            })

    missing_profiles = sorted(p for p in expected_profiles if p not in seen_names)
    too_few = len(checked_files) < int(min_profiles)
    failed = bool(findings or missing_profiles or too_few)
    reasons: list[str] = []
    if too_few:
        reasons.append(f"checked {len(checked_files)} profiles < min_profiles={min_profiles}")
    if missing_profiles:
        reasons.append(f"missing expected profiles: {missing_profiles}")
    if findings:
        reasons.append(f"{len(findings)} drifted profile(s)")

    return {
        "status": "fail" if failed else "pass",
        "exit_code": 1 if failed else 0,
        "checked": len(checked_files),
        "checked_files": checked_files,
        "canonical_rule_count": len(canonical),
        "missing_profiles": missing_profiles,
        "drifted_count": len(findings),
        "reason": "; ".join(reasons) if reasons else "all profiles match",
        "findings": findings,
    }


def render_canonical_block(canonical_spec: Mapping[str, Any]) -> str:
    """Render canonical Markdown numbered block ready to paste into profiles."""
    raw_rules = canonical_spec.get("rules", [])
    items = [(i + 1, str(r)) for i, r in enumerate(raw_rules)] if isinstance(raw_rules, list) else sorted((int(k), str(v)) for k, v in raw_rules.items())
    return "\n".join(f"{n}. {txt}" for n, txt in items) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="profile-drift-lint", description="Lint bot profiles against canonical rules.")
    ap.add_argument("--canonical", type=Path, required=True, help="Canonical rules JSON file.")
    ap.add_argument("--profiles-dir", type=Path, help="Directory of *.md bot profiles.")
    ap.add_argument("--min-profiles", type=int, default=1, help="Minimum eligible profiles required (fail closed).")
    ap.add_argument("--render-block", action="store_true", help="Print canonical Markdown rules block.")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args(argv)

    spec = json.loads(args.canonical.read_text(encoding="utf-8"))
    if args.render_block:
        sys.stdout.write(render_canonical_block(spec))
        return 0
    if not args.profiles_dir:
        ap.error("--profiles-dir is required unless --render-block is set")
    res = lint_profiles(args.profiles_dir.resolve(), spec, min_profiles=args.min_profiles)
    print(json.dumps(res, indent=2) if args.as_json else f"DRIFT-LINT {res['status'].upper()}: checked={res['checked']} ({res['reason']})")
    return int(res["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
