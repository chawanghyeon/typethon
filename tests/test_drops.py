import re
from pathlib import Path

import pytest
from native import GUARD, PROGRAMS

from typethon import driver
from typethon.mir import Body, Drop

ZEROING = re.compile(r"\b_\d+((\.|->)\w+)* = (\([^()]*\))?\{0\};|->(data|ptr|slots) = NULL|has = false")


def drops(body: Body) -> list[Drop]:
    return [s for block in body.blocks for s in block.statements if isinstance(s, Drop)]


def named_drops(source: str, name: str) -> list[Drop]:
    _, bodies = driver.lower("def main() -> None:\n" + source + GUARD)
    body = bodies[0]
    return [d for d in drops(body) if body.locals[d.place.local].name == name and not d.place.projection]


def test_a_moved_value_is_not_dropped() -> None:
    assert named_drops('    s = "a"\n    t = s\n    print(t)\n', "s") == []


def test_a_value_moved_on_one_path_is_dropped_under_a_flag() -> None:
    source = '    s = "a"\n    t = ""\n    if len(t) == 0:\n        t = s\n    print(t)\n'
    (drop,) = named_drops(source, "s")
    assert drop.flag is not None


def test_a_value_always_assigned_is_dropped_without_a_flag() -> None:
    (drop,) = named_drops('    s = "a"\n    print(s)\n', "s")
    assert drop.flag is None


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_no_storage_is_zeroed_to_make_a_drop_harmless(path: Path) -> None:
    code = driver.to_c(path.read_text())
    body = code[code.index("static void tt_drop_") :]
    assert ZEROING.findall(body) == []
