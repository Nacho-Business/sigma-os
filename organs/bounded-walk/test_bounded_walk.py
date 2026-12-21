"""Cold pytest verifier for organs/bounded-walk."""
import math
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import bounded_walk as bw


def test_iter_bounded_files_prunes_and_skips_reparse(tmp_path: Path):
    (tmp_path / "keep").mkdir()
    (tmp_path / "keep" / "ok.txt").write_text("hi", encoding="utf-8")
    for bad in (".git", ".venv", ".lake", "mirror", "biography_backup"):
        d = tmp_path / bad
        d.mkdir()
        (d / "skip.txt").write_text("no", encoding="utf-8")
    found = [rel for rel, _ in bw.iter_bounded_files(tmp_path)]
    assert found == ["keep/ok.txt"]

    class FakeEntry:
        def __init__(self, sym: bool):
            self._sym = sym

        def is_symlink(self) -> bool:
            return self._sym

    assert bw.is_reparse_or_symlink(FakeEntry(False), SimpleNamespace(st_file_attributes=0x10)) is False
    assert bw.is_reparse_or_symlink(FakeEntry(False), SimpleNamespace(st_file_attributes=bw.REPARSE_POINT_ATTR)) is True
    assert bw.is_reparse_or_symlink(FakeEntry(True), SimpleNamespace(st_file_attributes=0x10)) is True


def test_coprime_step_full_period_for_all_sizes():
    for n in range(1, 65):
        step = bw.coprime_step(n, 4)
        assert math.gcd(n, step) == 1
        visited = {(i * step) % n for i in range(n)}
        assert len(visited) == n


def test_same_meter_targets_never_matches_none_keys():
    keys = {"api-a": "k1", "api-b": "k1", "api-c": "k2", "local-1": None, "local-2": None}
    chain = list(keys)
    assert bw.same_meter_targets("api-a", chain, keys.get) == ["api-a", "api-b"]
    assert bw.same_meter_targets("api-c", chain, keys.get) == ["api-c"]
    assert bw.same_meter_targets("local-1", chain, keys.get) == ["local-1"]
