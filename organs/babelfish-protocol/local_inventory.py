#!/usr/bin/env python3
"""Show what is in a local export folder using file metadata.

Consumer: BabelFish offline-first onboarding in START_HERE.md.
Verifier: test_local_inventory.py.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import stat

PRUNE_DIRS = frozenset({".git", ".venv", "node_modules", "__pycache__", ".cache"})
KNOWN_FORMATS = frozenset({"csv", "html", "json", "jsonl", "md", "pdf", "txt", "zip"})
REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def _linked(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & REPARSE_POINT)


def inventory(root: Path) -> dict[str, object]:
    info = root.lstat()
    if _linked(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError("Choose a local directory containing your exports.")

    stack = [root]
    formats: Counter[str] = Counter()
    size = skipped = unreadable = 0
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as children:
                for entry in children:
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        unreadable += 1
                        continue
                    if _linked(info):
                        skipped += 1
                    elif stat.S_ISDIR(info.st_mode):
                        if entry.name.lower() in PRUNE_DIRS:
                            skipped += 1
                        else:
                            stack.append(Path(entry.path))
                    elif stat.S_ISREG(info.st_mode):
                        suffix = Path(entry.name).suffix.lower().lstrip(".")
                        formats[suffix if suffix in KNOWN_FORMATS else "other"] += 1
                        size += info.st_size
                    else:
                        skipped += 1
        except OSError:
            unreadable += 1

    return {
        "status": "partial" if unreadable else "complete",
        "quest_verified": bool(formats.keys() & KNOWN_FORMATS),
        "files": sum(formats.values()),
        "bytes": size,
        "formats": dict(sorted(formats.items())),
        "skipped": skipped,
        "unreadable": unreadable,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="See what you brought home, offline.")
    parser.add_argument("directory", type=Path, help="Directory containing your local export files.")
    parser.add_argument("--json", action="store_true", help="Print the summary as JSON.")
    args = parser.parse_args(argv)
    try:
        result = inventory(args.directory)
    except (OSError, ValueError):
        parser.error("choose a readable local directory containing your exports")
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Local inventory: {result['files']} files, {result['bytes']:,} bytes")
        for kind, count in result["formats"].items():
            print(f"  {kind.upper()}: {count}")
        if result["skipped"] or result["unreadable"]:
            print(f"  Skipped: {result['skipped']}, unreadable: {result['unreadable']}")
        if result["quest_verified"]:
            print("First quest complete. Found a recognized local file format.")
        else:
            print("First quest open. Try a folder with a saved export or document.")
    return 1 if result["status"] == "partial" else 0


if __name__ == "__main__":
    raise SystemExit(main())
