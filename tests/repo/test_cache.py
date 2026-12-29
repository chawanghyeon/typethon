import os
import time
from pathlib import Path

import pytest
from support import cache


def test_the_cache_is_kept_below_its_limit_by_the_space_its_files_take(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cache, "FOLDER", tmp_path)
    (tmp_path / "pruned").touch()
    os.utime(tmp_path / "pruned", (0, 0))
    now = time.time()
    for age in range(8):
        path = tmp_path / "run" / str(age)
        cache.store(path, b"small")
        os.utime(path, (now - age, now - age))
    taken = (tmp_path / "run" / "0").stat().st_blocks * 512
    monkeypatch.setattr(cache, "KEPT_BYTES", 3 * taken)
    cache.prune()
    assert sorted(p.name for p in (tmp_path / "run").iterdir()) == ["0", "1", "2"]
