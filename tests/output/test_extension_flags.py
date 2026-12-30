from pathlib import Path

from support.native import both

FLAGS = """from dataclasses import dataclass
from datetime import date, timezone
from enum import Flag


class Need(Flag):
    NONE = 0
    PLUG = 1
    AWAY = 2


@dataclass
class Box:
    name: str
    need: Need = Need.NONE
    zone: timezone = timezone.utc


def shown(n: int, zone: timezone = timezone.utc, day: date = date.max) -> str:
    return f"{n} {zone} {day}"


def plugged(need: Need = Need.PLUG) -> bool:
    return Need.PLUG in need


def main() -> None:
    print(plugged(), Box("a"))


if __name__ == "__main__":
    main()
"""
CALLS = """import copy
from datetime import timezone

import mod
from mod import Box, Need

print(Box("a"), Box("b", Need.AWAY).need, Box("a").zone is timezone.utc)
print(mod.plugged(), mod.plugged(Need.AWAY), mod.plugged(Need(3)), mod.shown(3))
print(Need(3), Need.PLUG | Need.AWAY == Need(3), {Need(1): 2}[Need.PLUG], len({Need.PLUG, Need(1), Need.NONE}))
print(copy.copy(Need.PLUG), copy.deepcopy(Need(3)), ~Need.PLUG, bool(Need.NONE), Need.PLUG == 1)
box = Box("x")
held = box.need
box.need = Need.AWAY
print(held, box.need, box)
for given in (9, -5):
    try:
        print(Need(given))
    except ValueError as e:
        print(e)
"""


def test_python_reads_the_members_of_a_flag(tmp_path: Path) -> None:
    native, python = both(tmp_path, FLAGS, CALLS)
    assert native == python
