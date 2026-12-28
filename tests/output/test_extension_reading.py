from pathlib import Path

import pytest
from support.native import both
from support.sanitized_module import sanitized_lines

MODULE = """from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from typethon import inout


@dataclass
class Item:
    name: str


def ids(xs: list[UUID]) -> int:
    return len(xs)


def halves(xs: list[Fraction]) -> list[Fraction]:
    return [x / 2 for x in xs]


def pairs(xs: list[tuple[UUID, UUID]]) -> int:
    return len(xs)


def named(d: dict[Path, UUID]) -> int:
    return len(d)


def valued(d: dict[str, UUID]) -> int:
    return len(d)


def ones(d: dict[str, Literal[1]]) -> int:
    return len(d)


def tables(d: dict[str, dict[str, int]]) -> int:
    return len(d)


def shown(x: Any) -> str:
    return str(x)


def numbers(xs: set[int]) -> list[int]:
    return sorted(xs)


def spots(xs: set[tuple[int, int]]) -> list[tuple[int, int]]:
    return sorted(xs)


def prices(xs: set[Decimal]) -> int:
    return len(xs)


def place(p: Path) -> str:
    return str(p)


def text(p: str | Path) -> str:
    return str(p)


def grown(xs: inout[set[int]], n: int) -> set[int]:
    for i in range(n):
        xs.add(i)
    xs.discard(1)
    return {x * 2 for x in xs}
"""
CHANGING = """from fractions import Fraction
from pathlib import Path, PosixPath
from uuid import UUID

import mod


def tried(call):
    try:
        print(call())
    except (ArithmeticError, RuntimeError, TypeError, ValueError) as e:
        print(type(e).__name__, e)


class Held:
    box = None

    def change(self):
        if Held.box:
            Held.box.clear()
            Held.junk = [bytearray(60) for _ in range(2000)]


class Id(UUID, Held):
    @property
    def bytes(self):
        self.change()
        return UUID.bytes.fget(self)


class Half(Fraction, Held):
    @property
    def numerator(self):
        self.change()
        return 1


class Place(type(PosixPath()), Held):
    def __str__(self):
        self.change()
        return "x"


class Key(str, Held):
    def __repr__(self):
        self.change()
        return "Key()"


def boxed(made):
    Held.box = made
    return made


tried(lambda: mod.ids(boxed([Id(int=k) for k in range(50)])))
tried(lambda: mod.halves(boxed([Half(1, 2) for _ in range(50)])))
tried(lambda: mod.pairs(boxed([(Id(int=k), Id(int=k + 1)) for k in range(50)])))
tried(lambda: mod.named(boxed({Place(str(k)): UUID(int=k) for k in range(50)})))
tried(lambda: mod.valued(boxed({chr(k + 65): Id(int=k) for k in range(20)})))
tried(lambda: mod.ones(boxed({Key(k): int("5000") for k in "abc"})))
tried(lambda: mod.tables(boxed({Key(k): {"a": "x" * 3} for k in "abc"})))
tried(lambda: mod.shown(boxed({Key(k): {1, 2} for k in "abc"})))


class Growing(UUID):
    @property
    def bytes(self):
        if len(Held.box) < 9:
            Held.box.append(UUID(int=1))
        return UUID.bytes.fget(self)


class Moving(UUID):
    @property
    def bytes(self):
        for name in "ab" if "a" in Held.box else "":
            Held.box[name + "z"] = Held.box.pop(name)
        return UUID.bytes.fget(self)


tried(lambda: mod.ids(boxed([Growing(int=1)])))
tried(lambda: mod.valued(boxed({"a": Moving(int=1), "b": Moving(int=2)})))
"""


def test_a_list_or_dict_that_changes_while_it_is_read_raises(tmp_path: Path) -> None:
    changed = "changed size during iteration"
    assert sanitized_lines(MODULE, CHANGING, tmp_path) == [
        f"RuntimeError list {changed}",
        f"RuntimeError list {changed}",
        f"RuntimeError list {changed}",
        f"RuntimeError dictionary {changed}",
        f"RuntimeError dictionary {changed}",
        "ValueError ones() argument 'd' value of key Key() must be Literal[1], not 5000",
        "TypeError tables() argument 'd' value of key Key() value of key 'a' must be int, not str",
        "TypeError shown() argument 'x' value of key Key() must be a JSON value, not set",
        f"RuntimeError list {changed}",
        "RuntimeError dictionary keys changed during iteration",
    ]


INVALID = """from decimal import Decimal
from fractions import Fraction
from pathlib import PosixPath

import mod


def tried(call):
    try:
        print(call())
    except (RuntimeError, TypeError) as e:
        print(type(e).__name__, e)


class Apart(int):
    __hash__ = int.__hash__

    def __eq__(self, other):
        return False


class Free(Decimal):
    def __hash__(self):
        return 1


class Said(type(PosixPath())):
    def __str__(self):
        return self.name.replace("_", "/")


class Loud(str):
    def __str__(self):
        return "loud"


whole = Fraction(1, 2)
whole._denominator = 0
double = Fraction(1, 2)
double._numerator, double._denominator = 2, 4
tried(lambda: mod.halves([Fraction(-3, 4), Fraction(0)]))
tried(lambda: mod.halves([whole]))
tried(lambda: mod.halves([double]))
tried(lambda: mod.numbers({Apart(1), 1}))
tried(lambda: mod.numbers({Apart(1), 2}))
tried(lambda: mod.spots({(Apart(1), 2), (1, 2)}))
tried(lambda: mod.prices({Free("sNaN")}))
tried(lambda: mod.prices({Free("1.5")}))
tried(lambda: [mod.place(Said(name)) for name in ("a", "a_b", "_a", "__a", "_")])
tried(lambda: mod.place(Said("a__b")))
tried(lambda: mod.place(Said("a_._b")))
tried(lambda: mod.text(Loud("a")))
tried(lambda: mod.Item(**{1: 2}))
"""


def test_a_value_that_the_type_never_holds_is_refused(tmp_path: Path) -> None:
    assert sanitized_lines(MODULE, INVALID, tmp_path) == [
        "[Fraction(-3, 8), Fraction(0, 1)]",
        "TypeError halves() argument 'xs' item 0 must be Fraction, not Fraction not in lowest terms",
        "TypeError halves() argument 'xs' item 0 must be Fraction, not Fraction not in lowest terms",
        "TypeError numbers() argument 'xs' item 1 must be int, not int equal to another item",
        "[1, 2]",
        "TypeError spots() argument 'xs' item 0 must be tuple[int, int], not tuple equal to another item",
        "TypeError Cannot hash a signaling NaN value.",
        "1",
        "['a', 'a/b', '/a', '//a', '/']",
        "TypeError place() argument 'p' must be Path, not Said with a text no Path has",
        "TypeError place() argument 'p' must be Path, not Said with a text no Path has",
        "a",
        "TypeError keywords must be strings",
    ]


SETS = """import mod

for size in (0, 3, 8, 200):
    given = set(range(size))
    given.discard(2)
    made = mod.grown(given, size + 4)
    print(sorted(given) == [n for n in range(size + 4) if n != 1], sorted(made) == [n * 2 for n in sorted(given)])
print(mod.numbers({3, 1, True}), mod.spots({(1, 2), (0, 5)}))
"""


@pytest.mark.parametrize("layout", ["-DTT_PY_SET_LAYOUT=0", "-DTT_PY_SET_LAYOUT=1"])
def test_a_set_crosses_with_and_without_the_layout_of_the_interpreter(layout: str, tmp_path: Path) -> None:
    assert sanitized_lines(MODULE, SETS, tmp_path, layout) == [*["True True"] * 4, "[1, 3] [(0, 5), (1, 2)]"]


INSIDE = """import sys
import mod

try:
    import _xxsubinterpreters as interpreters
except ImportError:
    import _interpreters as interpreters

print(mod.numbers({2, 1}), flush=True)
again = "import sys\\ntry:\\n    import mod\\nexcept ImportError as e:\\n    print(e, flush=True)\\n"
for _ in range(4):
    other = interpreters.create()
    interpreters.run_string(other, again)
    interpreters.destroy(other)
kept = mod.Item("a")
del sys.modules["mod"]
import mod as later

print(later.numbers({2, 1}), isinstance(kept, later.Item), flush=True)
"""


def test_a_second_interpreter_of_the_process_cannot_share_the_module(tmp_path: Path) -> None:
    said = "module mod does not support loading in subinterpreters"
    assert sanitized_lines(MODULE, INSIDE, tmp_path) == ["[1, 2]", *[said] * 4, "[1, 2] True"]


ASKED = """from collections.abc import Callable
from typing import Any


def each(xs: list[Any], f: Callable[[int], int]) -> int:
    return f(len(xs))
"""
DEPTHS = """import mod


def depth(n=0):
    try:
        return depth(n + 1)
    except RecursionError:
        return n


inside = [1]
inside.append(inside)
before = depth()
for _ in range(300):
    try:
        mod.each(inside, abs)
    except RecursionError:
        pass
print(depth() == before)
"""


def test_a_refused_argument_leaves_the_recursion_limit_as_it_was(tmp_path: Path) -> None:
    got, want = both(tmp_path, ASKED, DEPTHS)
    assert got == want
