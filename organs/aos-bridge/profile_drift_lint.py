#!/usr/bin/env python3
"""profile_drift_lint.py - verify multi-bot profiles against one canonical rules file.

Eliminates pinned-rule drift across N bot profiles (missing rules, altered wording,
swapped rule slots, undeclared exceptions) while allowing explicit per-profile
allowances in canonical config.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

RULE_LINE_RE = re.compile(r"^\s*(\d+)\.\s+(.*\S)\s*$")


def _norm(text: str) -> str:
    return " ".join(text.strip().split()).lower()


def extract_numbered_rules(markdown_text: str) -> dict[int, str]:
    """Parse numbered rules (`1. ...`) from Markdown text."""
    rules: dict[int, str] = {}
    for line in markdown_text.splitlines():
        m = RULE_LINE_RE.match(line)
        if m:
            num = int(m.group(1))
            if num not in rules:
                rules[num] = m.group(2).strip()
    return rules


def lint_profiles(
    profiles_dir: Path,
    canonical_spec: Mapping[str, Any],
) -> dict[str, Any]:
    """Lint all *.md profiles in profiles_dir against canonical_spec."""
    raw_rules = canonical_spec.get("rules", [])
    if isinstance(raw_rules, list):
        canonical = {idx + 1: str(r) for idx, r in enumerate(raw_rules)}
    elif isinstance(raw_rules, Mapping):
        canonical = {int(k): str(v) for k, v in raw_rules.items()}
    else:
        raise ValueError("canonical 'rules' must be a list or mapping")

    exempt = {str(x) for x in canonical_spec.get("exempt_profiles", [])}
    overrides = canonical_spec.get("allowed_overrides", {})

    findings: list[dict[str, Any]] = []
    checked = 0
    for md in sorted(profiles_dir.glob("*.md")):
        if md.name in exempt or md.stem in exempt:
            continue
        checked += 1
        found = extract_numbered_rules(md.read_text(encoding="utf-8", errors="replace"))
        prof_overrides = overrides.get(md.name) or overrides.get(md.stem) or {}
        missing: list[int] = []
        mismatched: list[dict[str, Any]] = []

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

        if missing or mismatched:
            findings.append({
                "profile": md.name,
                "missing_rules": missing,
                "mismatched_rules": mismatched,
            })

    return {
        "status": "fail" if findings else "pass",
        "exit_code": 1 if findings else 0,
        "checked": checked,
        "canonical_rule_count": len(canonical),
        "drifted_count": len(findings),
        "findings": findings,
    }


def render_canonical_block(canonical_spec: Mapping[str, Any]) -> str:
    """Render canonical Markdown numbered block ready to paste into profiles."""
    raw_rules = canonical_spec.get("rules", [])
    if isinstance(raw_rules, list):
        items = [(i + 1, str(r)) for i, r in enumerate(raw_rules)]
    else:
        items = sorted((int(k), str(v)) for k, v in raw_rules.items())
    return "\n".join(f"{n}. {txt}" for n, txt in items) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="profile-drift-lint", description="Lint bot profiles against canonical rules.")
    ap.add_argument("--canonical", type=Path, required=True, help="Canonical rules JSON file.")
    ap.add_argument("--profiles-dir", type=Path, help="Directory of *.md bot profiles.")
    ap.add_argument("--render-block", action="store_true", help="Print canonical Markdown rules block.")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args(argv)

    spec = json.loads(args.canonical.read_text(encoding="utf-8"))
    if args.render_block:
        sys.stdout.write(render_canonical_block(spec))
        return 0
    if not args.profiles_dir:
        ap.error("--profiles-dir is required unless --render-block is set")
    res = lint_profiles(args.profiles_dir.resolve(), spec)
    print(json.dumps(res, indent=2) if args.as_json else f"DRIFT-LINT {res['status'].upper()}: checked={res['checked']} drifted={res['drifted_count']}")
    return int(res["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
