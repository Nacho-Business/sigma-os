#!/usr/bin/env python3
"""verify_seed.py - verify integrity manifest, release safety gate, and organ tests.

Trust boundary note: SEED_MANIFEST.sha256, babelfish.png tEXt/zTXt hashes, and
Merkle roots verify structural correspondence and corruption detection against
the repository tree. They are NOT cryptographic signatures and do not establish
publisher identity on their own; verify git commits/hashes independently and
review source before executing extracted bootstrap payloads.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST_PATH = ROOT / "SEED_MANIFEST.sha256"
IGNORE_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules", "var", "logs", "kintsugi_smoke_shots"}
IGNORE_FILES = {"SEED_MANIFEST.sha256"}


def sha256_lf(path: Path) -> str:
    """Line-ending normalized SHA-256 so Windows and Linux checkouts match."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def iter_tracked_files(root: Path) -> list[Path]:
    files: list[tuple[str, Path]] = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part in IGNORE_DIRS for part in rel.parts):
            continue
        if rel.as_posix() in IGNORE_FILES or p.suffix == ".pyc":
            continue
        files.append((rel.as_posix(), p))
    files.sort(key=lambda item: item[0])
    return [p for _, p in files]


def write_manifest(root: Path = ROOT, manifest_path: Path = MANIFEST_PATH) -> int:
    files = iter_tracked_files(root)
    lines = [f"{sha256_lf(p)}  {p.relative_to(root).as_posix()}" for p in files]
    manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"MANIFEST WRITTEN: {len(lines)} files -> {manifest_path.name}")
    return len(lines)


def verify_manifest(root: Path = ROOT, manifest_path: Path = MANIFEST_PATH) -> tuple[bool, str]:
    if not manifest_path.is_file():
        return False, "SEED_MANIFEST.sha256 missing (run python verify_seed.py --write-manifest)"
    expected: dict[str, str] = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        digest, _, rel = line.partition("  ")
        expected[rel] = digest
    live = {p.relative_to(root).as_posix(): sha256_lf(p) for p in iter_tracked_files(root)}
    mismatch = [k for k in expected if live.get(k) != expected[k]]
    extra = [k for k in live if k not in expected]
    if mismatch or extra:
        return False, f"manifest mismatch={len(mismatch)} extra={len(extra)} (sample={mismatch[:3] or extra[:3]})"
    return True, f"{len(expected)}/{len(expected)} files verified"


def run_gate(root: Path = ROOT) -> tuple[bool, str]:
    gate_file = root / "organs/aos-bridge/public_release_gate.py"
    spec = importlib.util.spec_from_file_location("public_release_gate", gate_file)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    bl_path = root / "interop/examples/aos_private_blocklist.txt"
    terms, err = mod.load_blocklist_file(bl_path)
    res = mod.run_release_gate(
        root,
        private_terms=terms,
        require_llms=True,
        require_blocklist=True,
        blocklist_error=err,
        blocklist_path=bl_path,
    )
    if res["exit_code"] != 0:
        sample = "; ".join(f"{f['rule']}:{f['path']}" for f in res["findings"][:5])
        return False, f"{res['finding_count']} findings ({sample})"
    return True, "0 secrets, 0 personal paths, 0 private terms, 0 license contradictions"


def run_babelfish(root: Path = ROOT) -> tuple[bool, str]:
    bf_file = root / "organs/babelfish-protocol/babelfish.py"
    spec = importlib.util.spec_from_file_location("babelfish", bf_file)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    res = mod.verify_carrier(root / "babelfish.png", root)
    if res["exit_code"] != 0:
        return False, str(res.get("reason", "babelfish verify failed"))
    return True, f"merkle={str(res['merkle_root'])[:16]} files={res['source_files']}"


def run_pytest(root: Path = ROOT) -> tuple[bool, str]:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "organs", "-q"],
        cwd=str(root),
        capture_output=True,
        text=True,
        timeout=180,
    )
    summary = (proc.stdout.strip().splitlines() or ["no output"])[-1]
    if proc.returncode != 0:
        return False, f"{summary}\n{proc.stderr.strip()}"
    return True, summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify SIGMA-OS seed manifest, Babelfish carrier, release gate, and pytest suite.")
    ap.add_argument("--write-manifest", action="store_true", help="Regenerate SEED_MANIFEST.sha256 before verifying.")
    ap.add_argument("--skip-tests", action="store_true", help="Skip pytest run.")
    args = ap.parse_args(argv)

    if args.write_manifest:
        write_manifest()

    ok_manifest, msg_manifest = verify_manifest()
    print(f"MANIFEST: {'OK' if ok_manifest else 'FAIL'} ({msg_manifest})")

    ok_babel, msg_babel = run_babelfish()
    print(f"BABELFISH: {'OK' if ok_babel else 'FAIL'} ({msg_babel})")

    ok_gate, msg_gate = run_gate()
    print(f"RELEASE-GATE: {'OK' if ok_gate else 'FAIL'} ({msg_gate})")

    ok_tests = True
    if not args.skip_tests:
        ok_tests, msg_tests = run_pytest()
        print(f"PYTEST: {'OK' if ok_tests else 'FAIL'} ({msg_tests})")

    return 0 if (ok_manifest and ok_babel and ok_gate and ok_tests) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
