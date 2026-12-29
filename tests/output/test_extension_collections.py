from pathlib import Path

from support.native import both

COLLECTIONS = """from __future__ import annotations

from collections.abc import Iterator, MutableMapping, MutableSequence, MutableSet
from typing import Self

from typethon import inout


class Table(MutableMapping[str, int]):
    def __init__(self) -> None:
        self.held: dict[str, int] = {"a": 1, "b": 2}

    def __getitem__(self, key: str) -> int:
        return self.held[key]

    def __setitem__(self: inout[Self], key: str, value: int) -> None:
        self.held[key] = value

    def __delitem__(self: inout[Self], key: str) -> None:
        del self.held[key]

    def __iter__(self) -> Iterator[str]:
        yield from self.held

    def __len__(self) -> int:
        return len(self.held)


class Row(MutableSequence[int]):
    def __init__(self) -> None:
        self.held: list[int] = [3, 1, 2]

    def __getitem__(self, i: int) -> int:
        return self.held[i]

    def __setitem__(self: inout[Self], i: int, value: int) -> None:
        self.held[i] = value

    def __delitem__(self: inout[Self], i: int) -> None:
        del self.held[i]

    def __len__(self) -> int:
        return len(self.held)

    def insert(self: inout[Self], i: int, value: int) -> None:
        self.held.insert(i, value)


class Marks(MutableSet[int]):
    def __init__(self) -> None:
        self.held: set[int] = {1, 2}

    def __contains__(self, x: int) -> bool:
        return x in self.held

    def __iter__(self) -> Iterator[int]:
        yield from sorted(self.held)

    def __len__(self) -> int:
        return len(self.held)

    def add(self: inout[Self], x: int) -> None:
        self.held.add(x)

    def discard(self: inout[Self], x: int) -> None:
        self.held.discard(x)
"""

CALLS = """import mod


def told(act):
    try:
        return act()
    except Exception as e:
        return type(e).__name__, str(e).rpartition(".")[2]


m = mod.Table()
m.update({"q": 4})
m.update([("r", 5)])
m.update(mod.Table())
print(dict(m.items()), m.pop("q"), m.pop("q", None), m.pop("q", 7), told(lambda: m.pop("zz")), told(m.pop))
row = mod.Row()
row.extend([7, 8])
row.extend(mod.Row())
print(list(row), row.pop(), row.pop(0), told(lambda: row.extend(3))[0])
marks = mod.Marks()
print(marks.isdisjoint([5]), marks.isdisjoint({1}), marks.isdisjoint(mod.Marks()))
"""


COMPARED = """import mod


class Odd:
    def __eq__(self, other):
        return "asked"

    __hash__ = None


m = mod.Table()
m.update({"q": 4, "r": 5})
print(m == {"q": 4, "r": 5}, {"r": 5.0, "q": 4} == m, m != {"q": 4, "r": 5}, m == {"q": 4}, m == mod.Table(), m == m)
print(m == [("q", 4)], m == None, m == Odd(), m != 3)
marks = mod.Marks()
for x in (1, 2, 3):
    marks.add(x)
print(marks == {1, 2, 3}, {1, 2, 3} == marks, marks == {1, 2}, marks != {1, 2})
print(marks == [1, 2, 3], marks == frozenset({3, 2, 1}))
print(marks <= {1, 2, 3, "x"}, marks < {1, 2, 3}, marks >= {2}, {1} < marks, marks > {1, 9})
try:
    print(marks < 3)
except TypeError as e:
    print(e)
"""


def test_an_object_equals_the_python_dict_or_set_with_the_same_items(tmp_path: Path) -> None:
    got, want = both(tmp_path, COLLECTIONS, COMPARED)
    assert got == want


def test_a_class_gives_python_the_methods_of_its_collection_base(tmp_path: Path) -> None:
    got, want = both(tmp_path, COLLECTIONS, CALLS)
    assert got == want
