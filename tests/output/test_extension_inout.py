from pathlib import Path

import pytest
from support.native import both, build_extension, clean_output, module_output, reported, run_importing

from typethon.diagnostics.errors import CompileError

CHANGES = """from typethon import inout


def grow(xs: inout[list[int]], n: int) -> int:
    for i in range(n):
        xs.append(i)
    xs[0] = 9
    return len(xs)


def drain(words: inout[list[str]]) -> None:
    while words:
        words.pop()


def pad(xs: inout[list[int | None]]) -> None:
    xs.append(None)


def tally(counts: inout[dict[str, int]], words: list[str]) -> None:
    for w in words:
        counts[str(w)] = counts.get(w, 0) + 1
    if "gone" in counts:
        del counts["gone"]


def mark(seen: inout[set[int]], n: int) -> None:
    seen.add(n)
    seen.discard(n - 1)


def name(names: inout[set[str]], word: str) -> None:
    names.add(str(word))


def halve(xs: inout[list[int]], by: list[int]) -> None:
    for i in range(len(by)):
        xs[i] = xs[i] // by[i]


def loud(xs: inout[list[int]], seen: inout[dict[str, int]]) -> None:
    xs.append(1)
    print("loud")
    seen["late"] = 1


class Log:
    def __init__(self, xs: inout[list[int]]) -> None:
        xs.append(7)
        self.n: int = len(xs)

    def copy_to(self, xs: inout[list[int]]) -> None:
        xs.append(self.n)
"""

CHANGE_CALLS = """import sys, weakref, mod


class Kept(list):
    pass


class Word(str):
    pass


class Broken:
    def write(self, text):
        raise BrokenPipeError("pipe")


xs, other = [], Kept([4, 5])
same = xs
print(mod.grow(xs, 3), xs, same is xs, mod.grow(n=20, xs=other), other, type(other).__name__)
words, holes = [Word("a"), "b"], [1]
first = weakref.ref(words[0])
mod.drain(words)
mod.pad(holes)
print(words, first() is None, holes)
counts = {"b": 1, Word("gone"): 2, "a": 3}
key = weakref.ref(list(counts)[1])
mod.tally(counts, ["c", "b", "d", "c"])
print(counts, key() is None)
for n in (3, 11, 19, 4, 12, 40, 41, 7, 8, 9):
    seen = {3, 11, 19, 27}
    seen.discard(11)
    for k in range(n):
        mod.mark(seen, k * n)
    print(seen, seen.pop(), seen)
names = {"a"}
for k in range(20):
    mod.name(names, str(k % 12))
print(sorted(names), len(names))
xs = [8, 8, 8]
for by in ([2, 0], [1, 1, 1, 1]):
    try:
        mod.halve(xs, by)
    except (ZeroDivisionError, IndexError) as e:
        print(type(e).__name__, e, xs)
late = {"early": 0}
sys.stdout = Broken()
try:
    mod.loud(xs, late)
except BrokenPipeError as e:
    sys.stdout = sys.__stdout__
    print(type(e).__name__, e, xs, late)
log = mod.Log(xs)
log.copy_to(xs)
print(log.n, xs)
"""


def test_a_list_dict_or_set_shows_what_a_call_changed_also_when_it_raises(tmp_path: Path) -> None:
    got, want = both(tmp_path, CHANGES, CHANGE_CALLS)
    assert got == want


DRAINED = """from typethon import inout


def drain(words: inout[list[str]], counts: inout[dict[str, int]]) -> None:
    words.clear()
    counts.clear()
"""

WATCHED = """import weakref, mod


class Word(str):
    pass


words, counts, seen = [Word("a")], {"a": 1}, []
watch = weakref.ref(words[0], lambda gone: seen.append((words[:], dict(counts))))
mod.drain(words, counts)
print(seen)
"""


def test_an_item_a_call_removes_is_released_after_every_argument_is_written_back(tmp_path: Path) -> None:
    assert module_output(DRAINED, WATCHED, tmp_path) == "[([], {})]\n"


TWICE = """from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Box:
    n: int


def merge(xs: inout[list[int]], ys: list[int]) -> None:
    for y in ys:
        xs.append(y)


def swap(xs: inout[list[int]], ys: inout[list[int]]) -> None:
    xs[0], ys[0] = ys[0], xs[0]


def gather(xs: inout[list[int]], *rest: list[int]) -> None:
    for ys in rest:
        xs.append(len(ys))


def extend(d: inout[dict[str, int]], more: dict[str, int] | None) -> None:
    if more is not None:
        for k in more:
            d[str(k)] = more[k]


def unite(s: inout[set[int]], more: set[int]) -> None:
    for n in more:
        s.add(n)


def absorb(box: inout[Box], other: own[Box]) -> None:
    box.n += other.n
"""

TWICE_CALLS = """
mod.merge(xs, xs[:])
mod.swap(xs, ys)
mod.gather(xs, ys, [], ys)
mod.extend(d, {"b": 2})
mod.extend(d, None)
mod.unite(s, {2})
mod.absorb(box, mod.Box(4))
print(xs, ys, d, s, box)
"""


def test_one_object_given_twice_to_a_call_that_changes_it_raises_runtime_error(tmp_path: Path) -> None:
    build_extension(TWICE, tmp_path)
    given = "from collections import OrderedDict\nimport mod\n"
    given += "xs, ys, d, s, box = [1], [5], {'a': 1}, {1}, mod.Box(3)\n"
    calls = [
        "mod.merge(xs, xs)",
        "mod.merge(ys=xs, xs=xs)",
        "mod.swap(xs, xs)",
        "mod.gather(xs, ys, xs)",
        "mod.extend(d, d)",
        "mod.unite(s, s)",
        "mod.absorb(box, box)",
        "mod.merge(1, 1)",
        "mod.extend(OrderedDict(a=1), None)",
    ]
    out = clean_output(run_importing(given + reported(calls) + TWICE_CALLS, tmp_path)).splitlines()
    ends = "changes; pass a copy for one of them"
    assert out == [
        f"RuntimeError merge() argument 'ys' is the same list as 'xs', which merge() {ends}",
        f"RuntimeError merge() argument 'ys' is the same list as 'xs', which merge() {ends}",
        f"RuntimeError swap() argument 'ys' is the same list as 'xs', which swap() {ends}",
        f"RuntimeError gather() argument 'rest' item 1 is the same list as 'xs', which gather() {ends}",
        f"RuntimeError extend() argument 'more' is the same dict as 'd', which extend() {ends}",
        f"RuntimeError unite() argument 'more' is the same set as 's', which unite() {ends}",
        f"RuntimeError absorb() argument 'other' is the same Box as 'box', which absorb() {ends}",
        "TypeError merge() argument 'xs' must be list[int], not int",
        "TypeError extend() argument 'd' must be dict[str, int], not collections.OrderedDict",
        "[5, 1, 1, 0, 1] [1] {'a': 1, 'b': 2} {1, 2} Box(n=7)",
    ]


INSIDE = """from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Self

from typethon import inout, own


@dataclass
class Box:
    n: int

    def take(self: inout[Self], others: list[Box], by: dict[str, Box]) -> None:
        self.n += len(others) + len(by)


def lists(rows: list[list[int]], xs: inout[list[int]]) -> None:
    xs.append(len(rows))


def deep(rows: dict[str, tuple[int, list[int] | None]], xs: inout[list[int]]) -> None:
    xs.append(len(rows))


def loose(data: Any, d: inout[dict[str, int]], s: inout[set[int]], b: inout[bytearray]) -> None:
    d["n"] = 1
    s.add(1)
    b.append(1)


def sets(groups: list[set[int]], s: inout[set[int]]) -> None:
    s.add(len(groups))


def raw(parts: list[bytearray], b: inout[bytearray]) -> None:
    b.append(len(parts))


def boxes(others: list[Box], box: inout[Box]) -> None:
    box.n += len(others)


def named(xs: inout[list[int]], **rows: list[int]) -> None:
    xs.append(len(rows))


def kept(rows: own[list[list[int]]], xs: inout[list[int]]) -> None:
    xs.append(len(rows))

"""


def test_an_object_that_a_call_changes_raises_inside_another_argument(tmp_path: Path) -> None:
    build_extension(INSIDE, tmp_path)
    given = "import mod\nxs, d, s, b, box = [1], {'a': 1}, {5}, bytearray(b'x'), mod.Box(3)\n"
    calls = [
        "mod.lists([[2], xs], xs)",
        "mod.lists([xs[:]], xs)",
        "mod.deep({'k': (1, xs)}, xs)",
        "mod.loose({'a': [1, d]}, d, s, b)",
        "mod.loose([(1, 2), {'a': [d.copy()]}], d, s, b)",
        "mod.sets([s], s)",
        "mod.raw([bytearray(), b], b)",
        "mod.boxes([mod.Box(1), box], box)",
        "box.take([], {'me': box})",
        "box.take([mod.Box(1)], {'me': mod.Box(2)})",
        "mod.named(xs, a=[], b=xs)",
        "mod.kept([xs], xs)",
        "mod.lists([1], xs)",
    ]
    shown = "\nprint(xs, d, s, b, box)\n"
    out = clean_output(run_importing(given + reported(calls) + shown, tmp_path)).splitlines()
    ends = "changes; pass a copy for one of them"
    assert out == [
        f"RuntimeError lists() argument 'rows' item 1 is the same list as 'xs', which lists() {ends}",
        f"RuntimeError deep() argument 'rows' value of key 'k' item 1 is the same list as 'xs', which deep() {ends}",
        f"RuntimeError loose() argument 'data' value of key 'a' item 1 is the same dict as 'd', which loose() {ends}",
        f"RuntimeError sets() argument 'groups' item 0 is the same set as 's', which sets() {ends}",
        f"RuntimeError raw() argument 'parts' item 1 is the same bytearray as 'b', which raw() {ends}",
        f"RuntimeError boxes() argument 'others' item 1 is the same Box as 'box', which boxes() {ends}",
        f"RuntimeError Box.take() argument 'by' value of key 'me' is the same Box as 'self', which Box.take() {ends}",
        f"RuntimeError named() argument 'rows' value of key 'b' is the same list as 'xs', which named() {ends}",
        f"RuntimeError kept() argument 'rows' item 0 is the same list as 'xs', which kept() {ends}",
        "TypeError lists() argument 'rows' item 0 must be list[int], not int",
        "[1, 1] {'a': 1, 'n': 1} {1, 5} bytearray(b'x\\x01') Box(n=5)",
    ]


@pytest.mark.parametrize(
    ("contract", "why"),
    [
        ("list[list[int]]", "writing it back would leave a copy in place of each list.int. the caller holds"),
        ("dict[str, Box]", "writing it back would leave a copy in place of each Box the caller holds"),
        ("int", "a call from Python cannot give the caller's variable a new value"),
    ],
)
def test_an_inout_parameter_python_cannot_see_change_is_a_compile_error(
    contract: str, why: str, tmp_path: Path
) -> None:
    source = TWICE + f"\n\ndef change(x: inout[{contract}]) -> None:\n    print(x)\n"
    with pytest.raises(CompileError, match=why):
        build_extension(source, tmp_path)
