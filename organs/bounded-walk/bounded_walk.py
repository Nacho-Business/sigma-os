#!/usr/bin/env python3
"""Pure-stdlib bounded filesystem walk and scheduler hygiene primitives."""
from __future__ import annotations

import math
import os
import stat
from pathlib import Path
from typing import Iterator

DEFAULT_PRUNE_DIRS = frozenset({
    ".git", ".venv", "node_modules", "__pycache__", ".cache",
    ".next", "dist", "build", ".lake", "mirror", "mirror_control",
    "biography_backup", "knots_attic",
})
REPARSE_POINT_ATTR = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def is_reparse_or_symlink(entry: os.DirEntry, st: os.stat_result | None = None) -> bool:
    """True for symlinks and Windows NTFS reparse points/junctions."""
    try:
        if entry.is_symlink():
            return True
        if st is None:
            st = entry.stat(follow_symlinks=False)
        return bool(getattr(st, "st_file_attributes", 0) & REPARSE_POINT_ATTR)
    except OSError:
        return True


def iter_bounded_files(
    root: Path,
    *,
    prune_dirs: frozenset[str] = DEFAULT_PRUNE_DIRS,
    skip_dotfiles: bool = False,
) -> Iterator[tuple[str, os.stat_result]]:
    """Yield (posix_relpath, stat_result) without per-file resolve() syscalls."""
    root_resolved = Path(root).resolve()
    stack = [root_resolved]
    while stack:
        cur = stack.pop()
        try:
            dir_rel = cur.relative_to(root_resolved)
            sc = os.scandir(cur)
        except (OSError, ValueError):
            continue
        with sc:
            for entry in sc:
                name = entry.name
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if is_reparse_or_symlink(entry, st):
                    continue
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                if is_dir:
                    if name.lower() in prune_dirs or (skip_dotfiles and name.startswith(".")):
                        continue
                    stack.append(cur / name)
                    continue
                try:
                    rel = (dir_rel / name).as_posix()
                except ValueError:
                    continue
                yield rel, st


def coprime_step(n: int, preferred: int = 4) -> int:
    """Return step s coprime to n (gcd(n, s) == 1) so rotation visits all n items."""
    if n <= 1:
        return 1
    step = preferred % n or 1
    while math.gcd(n, step) != 1:
        step = (step + 1) % n or 1
    return step


def same_meter_targets(model: str, chain: list[str], key_of) -> list[str]:
    """Return models sharing the same non-None key meter; keyless seats never match."""
    target_key = key_of(model)
    if target_key is None:
        return [model]
    matched = [m for m in chain if key_of(m) == target_key]
    return matched or [model]
