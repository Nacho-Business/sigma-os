#!/usr/bin/env python3
"""Tests for organs/babelfish-protocol/babelfish.py."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from babelfish import (
    CHUNK_KEYWORD,
    GROW_CHUNK_KEYWORD,
    _fallback_minimal_png,
    build_padded_tree,
    decode_carrier,
    embed_text_chunk,
    embed_ztxt_chunk,
    extract_grow,
    extract_text_chunk,
    extract_ztxt_chunk,
    mint_carrier,
    prove_multiproof,
    selftest,
    verify_carrier,
    verify_multiproof,
)


def test_png_text_and_ztxt_roundtrip_and_tamper_detection() -> None:
    png = embed_text_chunk(_fallback_minimal_png(), CHUNK_KEYWORD, '{"hello":"fish"}')
    assert extract_text_chunk(png, CHUNK_KEYWORD) == '{"hello":"fish"}'
    png_z = embed_ztxt_chunk(png, GROW_CHUNK_KEYWORD, "print('grow')\n")
    assert extract_ztxt_chunk(png_z, GROW_CHUNK_KEYWORD) == "print('grow')\n"

    # Flip one byte inside the payload chunk; PNG CRC check must fail closed.
    bad = png.replace(b'{"hello":"fish"}', b'{"hello":"XXXX"}')
    with pytest.raises(ValueError, match="CRC"):
        extract_text_chunk(bad, CHUNK_KEYWORD)


def test_steiner_multiproof_and_repo_drift_detection(tmp_path: Path) -> None:
    assert selftest() == 0
    leaves = [hashlib.sha256(f"n{i}".encode()).hexdigest() for i in range(16)]
    depth, levels = build_padded_tree(leaves)
    proof = prove_multiproof(depth, levels, [0, 5, 11])
    assert verify_multiproof(levels[0][0], depth, [0, 5, 11], {0: leaves[0], 5: leaves[5], 11: leaves[11]}, proof)

    repo = tmp_path / "repo"
    (repo / "boot").mkdir(parents=True)
    (repo / "README.md").write_text("# Seed\n", encoding="utf-8")
    (repo / "boot/mag_grow.py").write_text("X = 1\n", encoding="utf-8")
    img_path = repo / "babelfish.png"

    minted = mint_carrier(repo, img_path)
    assert minted["source_files"] == 2 and minted["grow_sha256"]
    decoded = decode_carrier(img_path)
    assert decoded["schema"] == "sigma_babelfish.v1" and decoded["grow_sha256"]
    assert verify_carrier(img_path, repo)["exit_code"] == 0

    extracted = extract_grow(img_path, tmp_path / "out_grow.py")
    assert extracted["sha256"] == decoded["grow_sha256"]
    assert (tmp_path / "out_grow.py").read_text(encoding="utf-8") == "X = 1\n"

    # Mutating source invalidates Merkle root; tampering zTXt fails extract_grow.
    (repo / "boot/mag_grow.py").write_text("X = 2\n", encoding="utf-8")
    drifted = verify_carrier(img_path, repo)
    assert drifted["exit_code"] == 1
    assert "drifted" in drifted["reason"]

    corrupt_img = tmp_path / "corrupt.png"
    corrupt_img.write_bytes(embed_ztxt_chunk(img_path.read_bytes(), GROW_CHUNK_KEYWORD, "X = 999\n"))
    with pytest.raises(ValueError, match="mismatch"):
        extract_grow(corrupt_img, tmp_path / "bad_grow.py")
