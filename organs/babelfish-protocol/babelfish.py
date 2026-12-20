#!/usr/bin/env python3
"""babelfish.py - SIGMA-OS Babelfish Protocol image carrier & Merkle multiproof verifier.

Mints `babelfish.png`: a high-contrast optical card readable by any vision LLM
("stick this image of a fish in your chat bot"), carrying an embedded PNG `tEXt`
chunk (`sigma_babelfish_v1`) anchored to the repo's deterministic source Merkle root.

Zero required dependencies for decode/verify/selftest (pure stdlib PNG codec).
Pillow (optional) renders the high-resolution Babel Fish optical card on `mint`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

PNG_SIG = b"\x89PNG\r\n\x1a\n"
CHUNK_KEYWORD = "sigma_babelfish_v1"
GROW_CHUNK_KEYWORD = "sigma_grow_py_v1"
EXCLUDE_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules", "var", "logs", "kintsugi_smoke_shots"}
EXCLUDE_FILES = {"babelfish.png", "SEED_MANIFEST.sha256"}


def _h_node(left: str, right: str) -> str:
    return hashlib.sha256(b"node:" + left.encode("ascii") + b":" + right.encode("ascii")).hexdigest()


def build_padded_tree(leaf_hashes: list[str]) -> tuple[int, list[dict[int, str]]]:
    """Build padded binary Merkle tree returning (depth, levels_top_down)."""
    pad = hashlib.sha256(b"\x00babel:pad").hexdigest()
    n = max(1, len(leaf_hashes))
    depth = max(1, (n - 1).bit_length())
    npad = 1 << depth
    lev = [leaf_hashes[i] if i < len(leaf_hashes) else pad for i in range(npad)]
    levels: list[dict[int, str]] = [dict(enumerate(lev))]
    for _ in range(depth):
        lev = [_h_node(lev[i], lev[i + 1]) for i in range(0, len(lev), 2)]
        levels.append(dict(enumerate(lev)))
    return depth, levels[::-1]


def prove_multiproof(depth: int, levels: list[dict[int, str]], indices: list[int]) -> list[str]:
    """Generate O(k log(n/k)) Steiner frontier fillers for queried leaf indices."""
    idxs = sorted(set(indices))
    fillers: list[str] = []

    def _rec(lvl: int, j: int) -> None:
        w = 1 << (depth - lvl)
        lo = j * w
        if not any(lo <= i < lo + w for i in idxs):
            fillers.append(levels[lvl][j])
            return
        if lvl == depth:
            return
        _rec(lvl + 1, 2 * j)
        _rec(lvl + 1, 2 * j + 1)

    _rec(0, 0)
    return fillers


def verify_multiproof(
    root_hex: str, depth: int, indices: list[int], leaf_map: dict[int, str], fillers: list[str]
) -> bool:
    """Verify O(k log(n/k)) multiproof against anchored root_hex."""
    idxs = sorted(set(indices))
    pos = [0]

    def _walk(lvl: int, j: int) -> str:
        w = 1 << (depth - lvl)
        lo = j * w
        if not any(lo <= i < lo + w for i in idxs):
            h = fillers[pos[0]]
            pos[0] += 1
            return h
        if lvl == depth:
            return leaf_map[lo]
        return _h_node(_walk(lvl + 1, 2 * j), _walk(lvl + 1, 2 * j + 1))

    try:
        recomputed = _walk(0, 0)
    except (IndexError, KeyError):
        return False
    return pos[0] == len(fillers) and recomputed == root_hex


def compute_source_merkle_root(repo_root: Path) -> tuple[str, int]:
    """Compute deterministic CRLF->LF Merkle root over all tracked repo source files."""
    candidates: list[tuple[str, Path]] = []
    for p in repo_root.rglob("*"):
        if not p.is_file() or p.suffix == ".pyc":
            continue
        rel = p.relative_to(repo_root)
        if any(part in EXCLUDE_DIRS for part in rel.parts) or rel.as_posix() in EXCLUDE_FILES:
            continue
        candidates.append((rel.as_posix(), p))
    leaves: list[str] = []
    for rel_posix, p in sorted(candidates, key=lambda item: item[0]):
        data = p.read_bytes().replace(b"\r\n", b"\n")
        digest = hashlib.sha256(rel_posix.encode("utf-8") + b"\x00" + data).hexdigest()
        leaves.append(digest)
    _, levels = build_padded_tree(leaves)
    return levels[0][0], len(leaves)


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def _iter_png_chunks(png_bytes: bytes) -> list[tuple[bytes, bytes]]:
    if not png_bytes.startswith(PNG_SIG):
        raise ValueError("invalid PNG signature")
    pos = len(PNG_SIG)
    chunks: list[tuple[bytes, bytes]] = []
    while pos < len(png_bytes):
        if pos + 12 > len(png_bytes):
            raise ValueError("truncated PNG chunk")
        length = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
        ctype = png_bytes[pos + 4 : pos + 8]
        end = pos + 8 + length
        if end + 4 > len(png_bytes):
            raise ValueError("truncated PNG payload")
        data = png_bytes[pos + 8 : end]
        crc_got = struct.unpack(">I", png_bytes[end : end + 4])[0]
        crc_exp = zlib.crc32(ctype + data) & 0xFFFFFFFF
        if crc_got != crc_exp:
            raise ValueError(f"PNG CRC mismatch in {ctype!r}")
        chunks.append((ctype, data))
        pos = end + 4
        if ctype == b"IEND":
            break
    return chunks


def _embed_custom_chunk(png_bytes: bytes, ctype: bytes, keyword: str, body: bytes) -> bytes:
    """Replace prior matching keyword chunk of type ctype and insert before IEND."""
    key_b = keyword.encode("latin-1")
    chunks = _iter_png_chunks(png_bytes)
    out = [PNG_SIG]
    new_chunk = _png_chunk(ctype, body)
    inserted = False
    for cur_type, data in chunks:
        if cur_type == ctype and data.startswith(key_b + b"\x00"):
            continue
        if cur_type == b"IEND" and not inserted:
            out.append(new_chunk)
            inserted = True
        out.append(_png_chunk(cur_type, data))
    if not inserted:
        out.append(new_chunk)
    return b"".join(out)


def embed_text_chunk(png_bytes: bytes, keyword: str, text: str) -> bytes:
    """Embed uncompressed Latin-1 tEXt chunk."""
    return _embed_custom_chunk(png_bytes, b"tEXt", keyword, keyword.encode("latin-1") + b"\x00" + text.encode("latin-1"))


def extract_text_chunk(png_bytes: bytes, keyword: str = CHUNK_KEYWORD) -> str:
    """Extract Latin-1 text from named PNG tEXt chunk, verifying all chunk CRCs."""
    prefix = keyword.encode("latin-1") + b"\x00"
    for ctype, data in _iter_png_chunks(png_bytes):
        if ctype == b"tEXt" and data.startswith(prefix):
            return data[len(prefix) :].decode("latin-1")
    raise KeyError(f"missing PNG tEXt chunk: {keyword}")


def embed_ztxt_chunk(png_bytes: bytes, keyword: str, text: str) -> bytes:
    """Embed zlib-compressed UTF-8/Latin-1 payload inside standard PNG zTXt chunk."""
    comp = zlib.compress(text.encode("utf-8"), level=9)
    return _embed_custom_chunk(png_bytes, b"zTXt", keyword, keyword.encode("latin-1") + b"\x00\x00" + comp)


def extract_ztxt_chunk(png_bytes: bytes, keyword: str = GROW_CHUNK_KEYWORD) -> str:
    """Extract and decompress PNG zTXt chunk, verifying CRCs and compression byte."""
    prefix = keyword.encode("latin-1") + b"\x00\x00"
    for ctype, data in _iter_png_chunks(png_bytes):
        if ctype == b"zTXt" and data.startswith(prefix):
            return zlib.decompress(data[len(prefix) :]).decode("utf-8")
    raise KeyError(f"missing PNG zTXt chunk: {keyword}")


def _fallback_minimal_png() -> bytes:
    ihdr = struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + (b"\x0f\x17\x2a" * 16) for _ in range(16))
    return PNG_SIG + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(raw)) + _png_chunk(b"IEND", b"")


def _render_card_png(payload: dict[str, Any]) -> bytes:
    """Use the exact optical load card, with the original renderer as fallback."""
    optical_card = Path(__file__).resolve().with_name("load_card.png")
    if optical_card.is_file():
        return optical_card.read_bytes()
    try:
        from babelfish_card import render_optical_card_png
    except ImportError:
        import importlib.util

        card_path = Path(__file__).resolve().with_name("babelfish_card.py")
        if card_path.is_file():
            spec = importlib.util.spec_from_file_location("babelfish_card", card_path)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                rendered = mod.render_optical_card_png(payload)
                if rendered is not None:
                    return rendered
        return _fallback_minimal_png()
    rendered = render_optical_card_png(payload)
    return rendered if rendered is not None else _fallback_minimal_png()


def build_payload(repo_root: Path) -> dict[str, Any]:
    root_hex, count = compute_source_merkle_root(repo_root)
    grow_path = repo_root / "boot" / "mag_grow.py"
    grow_sha = hashlib.sha256(grow_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() if grow_path.is_file() else ""
    return {
        "schema": "sigma_babelfish.v1",
        "repo": "github.com/Nacho-Business/sigma-os",
        "merkle_root": root_hex,
        "source_files": count,
        "grow_chunk": GROW_CHUNK_KEYWORD if grow_sha else None,
        "grow_sha256": grow_sha or None,
        "articles": ["Consent", "Proof", "Retention", "Size", "Honesty", "Verifier", "Boundary"],
        "discovery_interview": ["coordination_shape", "approval_strictness", "host_isolation", "quota_windows", "active_lineup", "private_boundaries"],
        "commands": {"mag_grow": "python boot/mag_grow.py --probe", "verify_seed": "python verify_seed.py", "profile_drift_lint": "python organs/aos-bridge/profile_drift_lint.py", "public_release_gate": "python organs/aos-bridge/public_release_gate.py"},
    }


def mint_carrier(repo_root: Path, out_path: Path) -> dict[str, Any]:
    payload = build_payload(repo_root)
    png = _render_card_png(payload)
    png = embed_text_chunk(png, CHUNK_KEYWORD, json.dumps(payload, sort_keys=True, separators=(",", ":")))
    grow_path = repo_root / "boot" / "mag_grow.py"
    if grow_path.is_file():
        grow_text = grow_path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
        png = embed_ztxt_chunk(png, GROW_CHUNK_KEYWORD, grow_text)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(png)
    return {"status": "minted", "path": str(out_path), "bytes": len(png), "merkle_root": payload["merkle_root"], "grow_sha256": payload["grow_sha256"], "source_files": payload["source_files"]}


def decode_carrier(png_path: Path) -> dict[str, Any]:
    data = json.loads(extract_text_chunk(png_path.read_bytes(), CHUNK_KEYWORD))
    if not isinstance(data, dict) or data.get("schema") != "sigma_babelfish.v1":
        raise ValueError("unexpected babelfish payload schema")
    return data


def extract_grow(png_path: Path, out_path: Path) -> dict[str, Any]:
    """Extract zTXt-embedded mag_grow.py only if SHA-256 matches signed payload."""
    raw = png_path.read_bytes()
    payload = json.loads(extract_text_chunk(raw, CHUNK_KEYWORD))
    exp_sha = payload.get("grow_sha256")
    if not exp_sha:
        raise ValueError("image contains no grow_sha256 anchor")
    src = extract_ztxt_chunk(raw, GROW_CHUNK_KEYWORD)
    got_sha = hashlib.sha256(src.encode("utf-8")).hexdigest()
    if got_sha != exp_sha:
        raise ValueError(f"grow_sha256 mismatch: {got_sha} != {exp_sha}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(src, encoding="utf-8", newline="\n")
    return {"status": "extracted", "path": str(out_path), "sha256": got_sha, "bytes": len(src)}


def verify_carrier(png_path: Path, repo_root: Path) -> dict[str, Any]:
    if not png_path.is_file():
        return {"status": "fail", "exit_code": 1, "reason": f"missing image: {png_path}"}
    try:
        raw = png_path.read_bytes()
        payload = json.loads(extract_text_chunk(raw, CHUNK_KEYWORD))
        if payload.get("grow_sha256"):
            got = hashlib.sha256(extract_ztxt_chunk(raw, GROW_CHUNK_KEYWORD).encode("utf-8")).hexdigest()
            if got != payload["grow_sha256"]:
                return {"status": "fail", "exit_code": 1, "reason": "embedded mag_grow zTXt sha256 mismatch"}
    except Exception as exc:  # noqa: BLE001 - explicit surface
        return {"status": "fail", "exit_code": 1, "reason": f"invalid babelfish chunk: {exc}"}
    live_root, live_count = compute_source_merkle_root(repo_root)
    if payload.get("merkle_root") != live_root or payload.get("source_files") != live_count:
        return {"status": "fail", "exit_code": 1, "reason": "repo source Merkle root drifted (re-mint babelfish.png)", "expected_root": payload.get("merkle_root"), "live_root": live_root}
    return {"status": "pass", "exit_code": 0, "merkle_root": live_root, "grow_sha256": payload.get("grow_sha256"), "source_files": live_count}


def selftest() -> int:
    leaves = [hashlib.sha256(f"leaf-{i}".encode()).hexdigest() for i in range(8)]
    depth, levels = build_padded_tree(leaves)
    root = levels[0][0]
    idxs = [1, 4, 7]
    proof = prove_multiproof(depth, levels, idxs)
    leaf_map = {i: leaves[i] for i in idxs}
    assert verify_multiproof(root, depth, idxs, leaf_map, proof) is True
    bad = dict(leaf_map)
    bad[1] = hashlib.sha256(b"tampered").hexdigest()
    assert verify_multiproof(root, depth, idxs, bad, proof) is False
    print("BABELFISH SELFTEST: PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="babelfish", description="SIGMA-OS Babelfish optical PNG carrier.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mint", help="Mint babelfish.png anchored to repo source Merkle root.")
    m.add_argument("--repo", type=Path, default=Path("."))
    m.add_argument("--out", type=Path, default=Path("babelfish.png"))
    d = sub.add_parser("decode", help="Decode embedded JSON payload from babelfish.png.")
    d.add_argument("image", type=Path)
    eg = sub.add_parser("extract-grow", help="Extract hash-verified mag_grow.py from babelfish.png zTXt chunk.")
    eg.add_argument("image", type=Path)
    eg.add_argument("--out", type=Path, default=Path("mag_grow.py"))
    v = sub.add_parser("verify", help="Verify babelfish.png PNG CRCs and repo Merkle root.")
    v.add_argument("image", type=Path)
    v.add_argument("--repo", type=Path, default=Path("."))
    v.add_argument("--json", action="store_true", dest="as_json")
    sub.add_parser("selftest", help="Run built-in Steiner multiproof selftest.")

    args = ap.parse_args(argv)
    if args.cmd == "selftest":
        return selftest()
    if args.cmd == "mint":
        print(json.dumps(mint_carrier(args.repo.resolve(), args.out.resolve()), indent=2))
        return 0
    if args.cmd == "decode":
        print(json.dumps(decode_carrier(args.image.resolve()), indent=2))
        return 0
    if args.cmd == "extract-grow":
        print(json.dumps(extract_grow(args.image.resolve(), args.out.resolve()), indent=2))
        return 0
    res = verify_carrier(args.image.resolve(), args.repo.resolve())
    print(json.dumps(res, indent=2) if args.as_json else f"BABELFISH {res['status'].upper()}: {res.get('reason') or res['merkle_root'][:16]}")
    return int(res["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
