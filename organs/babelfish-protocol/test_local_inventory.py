"""Cold tests for the BabelFish export inventory."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_inventory import inventory, main


def test_export_inventory_reports_metadata_without_opening_files(tmp_path: Path, monkeypatch, capsys) -> None:
    (tmp_path / "private-chat-title.JSON").write_bytes(b"private chat contents")
    nested = tmp_path / "notes"
    nested.mkdir()
    (nested / "private-note.md").write_bytes(b"note")
    (tmp_path / "backup.zip").write_bytes(b"archive")
    cache = tmp_path / ".cache"
    cache.mkdir()
    (cache / "pruned.txt").write_bytes(b"excluded")

    def refuse_open(*args, **kwargs):
        raise AssertionError("inventory opened an export file")

    monkeypatch.setattr(Path, "open", refuse_open)
    monkeypatch.setattr("builtins.open", refuse_open)
    assert main([str(tmp_path), "--json"]) == 0
    output = capsys.readouterr().out
    assert "private" not in output and str(tmp_path) not in output
    assert json.loads(output) == {
        "status": "complete", "quest_verified": True, "files": 3, "bytes": 32,
        "formats": {"json": 1, "md": 1, "zip": 1}, "skipped": 1, "unreadable": 0,
    }


def test_inventory_skips_links_and_reports_empty_folders(tmp_path: Path) -> None:
    exports = tmp_path / "exports"
    exports.mkdir()
    outside = tmp_path / "private.txt"
    outside.write_bytes(b"outside")
    assert inventory(exports)["files"] == 0
    try:
        (exports / "linked.txt").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    result = inventory(exports)
    assert result["files"] == 0 and result["skipped"] == 1 and result["quest_verified"] is False


def test_an_unrecognized_file_does_not_complete_the_quest(tmp_path: Path) -> None:
    (tmp_path / ".DS_Store").write_bytes(b"metadata")
    result = inventory(tmp_path)
    assert result["formats"] == {"other": 1} and result["quest_verified"] is False


def test_inventory_rejects_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as error:
        main([str(tmp_path / "absent")])
    assert error.value.code == 2
