import re
from pathlib import Path

import pytest
from support.native import GUARD, PROGRAMS, generated_c

from typethon import driver
from typethon.mir.body import Body, Drop, successors, unwind_of

ZEROING = re.compile(r"\b_\d+((\.|->)\w+)* = (\([^()]*\))?\{0\};|->(data|ptr|slots) = NULL|has = false")


def cleanup_blocks(body: Body) -> set[int]:
    seen: set[int] = set()
    work = [unwind_of(b.terminator) for b in body.blocks]
    while work:
        b = work.pop()
        if b is not None and b not in seen:
            seen.add(b)
            work += successors(body.blocks[b].terminator)
    return seen


def drops(body: Body, cleanup: bool = False) -> list[Drop]:
    unwinding = cleanup_blocks(body)
    blocks = [block for b, block in enumerate(body.blocks) if (b in unwinding) == cleanup]
    return [s for block in blocks for s in block.statements if isinstance(s, Drop)]


def named_drops(source: str, name: str, cleanup: bool = False) -> list[Drop]:
    _, bodies = driver.lower("def main() -> None:\n" + source + GUARD)
    body = bodies[0]
    return [d for d in drops(body, cleanup) if body.locals[d.place.local].name == name and not d.place.projection]


def test_a_moved_value_is_not_dropped() -> None:
    assert named_drops('    s = "a"\n    t = s\n    print(t)\n', "s") == []


def test_a_value_moved_on_one_path_is_dropped_under_a_flag() -> None:
    source = '    s = "a"\n    t = ""\n    if len(t) == 0:\n        t = s\n    print(t)\n'
    (drop,) = named_drops(source, "s")
    assert drop.flag is not None


def test_a_value_always_assigned_is_dropped_without_a_flag() -> None:
    (drop,) = named_drops('    s = "a"\n    print(s)\n', "s")
    assert drop.flag is None


def test_a_panic_drops_only_what_the_failing_call_leaves_initialized() -> None:
    source = '    s = "a"\n    t = s\n    print(len(t))\n'
    assert named_drops(source, "s", cleanup=True) == []
    (drop,) = named_drops(source, "t", cleanup=True)
    assert drop.flag is None


def test_a_value_assigned_by_a_call_that_panics_is_not_dropped() -> None:
    source = '    s = "a"\n    t = s + "b"\n'
    assert named_drops(source, "t", cleanup=True) == []
    assert all(d.flag is None for d in named_drops(source + "    print(t)\n", "t", cleanup=True))


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_no_storage_is_zeroed_to_make_a_drop_harmless(path: Path) -> None:
    code = generated_c(path)
    body = code[code.index("static void tt_drop_") :]
    assert ZEROING.findall(body) == []
