from pathlib import Path

import pytest
from support.native import GUARD, runs_as_cpython

PROGRAM = """from datetime import UTC, datetime

WALLS = [
    datetime(2024, 3, 10, 2, 30),
    datetime(2024, 3, 31, 2, 30),
    datetime(2024, 7, 1, 12, 0, 0, 250000),
    datetime(2024, 10, 6, 2, 15),
    datetime(2024, 10, 27, 1, 59, 59),
    datetime(2024, 10, 27, 2, 30),
    datetime(2024, 10, 27, 3, 0),
    datetime(2024, 11, 3, 1, 30),
    datetime(2025, 4, 6, 1, 45),
]
STAMPS = [1712331900, 1712335500, 1729989000, 1729992600, 1729996200, 1730611800, 1730615400, 1730619000]


def main() -> None:
    for wall in WALLS:
        for fold in [0, 1]:
            here = wall.replace(fold=fold)
            print(here, fold, here.timestamp(), here.astimezone(UTC), repr(here.astimezone()))
    for stamp in STAMPS:
        there = datetime.fromtimestamp(stamp)
        print(there, there.fold, there.timestamp())
"""


@pytest.mark.parametrize("zone", ["Europe/Berlin", "America/New_York", "Australia/Lord_Howe", "UTC"])
def test_naive_datetimes_follow_the_local_zone(zone: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TZ", zone)
    assert runs_as_cpython(PROGRAM + GUARD, tmp_path) == 0
