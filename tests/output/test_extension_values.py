from pathlib import Path

import pytest
from support.native import both, module_output, reported
from support.sanitized_module import sanitized_lines

from typethon import driver
from typethon.diagnostics.errors import CompileError

VALUES = """from collections.abc import Iterator
from functools import cache

from typethon import inout


class Counter:
    def __init__(self, n: int) -> None:
        self.n: int = n


table: dict[str, int] = {"a": 1}
names: list[str] = ["x"]
seen: set[int] = set()
counter = Counter(10)
last = 0
label = "none"


def put(key: str, n: int) -> int:
    global table, last, label
    table[key] = n
    last = n
    label = f"put {key}"
    return len(table)


def drop(key: str) -> int:
    global table
    return table.pop(key)


def shown() -> tuple[int, str, int]:
    return last, label, counter.n


def total() -> int:
    return sum(table.values())


def grow(xs: inout[list[str]], word: str) -> None:
    xs.append(word)


def remember(word: str) -> list[str]:
    global names, seen, counter
    grow(names, word)
    seen.add(len(word))
    counter.n += 1
    return names.copy()


def lengths() -> list[int]:
    return sorted(seen)


@cache
def doubled(n: int) -> int:
    print("doubling", n)
    return n * 2


class Names:
    def __init__(self, step: int) -> None:
        self.step: int = step

    def __iter__(self) -> Iterator[str]:
        for i in range(0, len(names), self.step):
            yield names[i]

    def __len__(self) -> int:
        return len(names)

    def __call__(self, word: str) -> int:
        global names
        names.append(word)
        return len(names)
"""

VALUE_CALLS = """import mod

print(mod.shown(), mod.total(), mod.put("b", 5), mod.put("a", 3), mod.total(), mod.shown())
print(mod.drop("a"), mod.total())
for key in ("a", "b"):
    try:
        print(mod.drop(key))
    except KeyError as e:
        print("KeyError", e, mod.put("c", 1))
print(mod.remember("four"), mod.remember("go"), mod.lengths(), mod.shown())
print(mod.doubled(4), mod.doubled(4), mod.doubled(5))
every = mod.Names(2)
print(list(every), len(every), every("new"), list(every))
"""


def test_a_function_changes_the_module_values_it_names_in_global(tmp_path: Path) -> None:
    got, want = both(tmp_path, VALUES, VALUE_CALLS)
    assert got == want


NESTED = """from collections.abc import Iterator

table: dict[str, int] = {}
other: list[int] = [1]


def put(key: str) -> None:
    global table
    table[key] = 1
    print("put", key)


def total() -> int:
    print("total")
    return len(table)


def add(n: int) -> int:
    global other
    other.append(n)
    return len(other)


def fail() -> int:
    global table
    table["failed"] = 0
    raise ValueError("fail")


def quiet(n: int) -> int:
    print("quiet")
    return n


class Keys:
    def __init__(self) -> None:
        self.made: int = 0

    def __iter__(self) -> Iterator[int]:
        for i in range(len(table)):
            yield i + len(table)
"""

NESTED_CALLS = """import sys

import mod


class Nested:
    def __init__(self, call):
        self.call, self.found, self.busy = call, [], False

    def write(self, text):
        if not self.busy:
            self.busy = True
            try:
                self.found.append(self.call())
            except RuntimeError as e:
                self.found.append(str(e))
            self.busy = False
        return len(text)


real = sys.stdout


def during(outer, inner):
    sys.stdout = nested = Nested(inner)
    outer()
    sys.stdout = real
    print(nested.found[0], len(set(map(str, nested.found))))


during(lambda: mod.put("a"), lambda: mod.put("b"))
during(lambda: mod.put("a"), lambda: mod.total())
during(lambda: mod.put("a"), lambda: mod.quiet(7))
during(lambda: mod.total(), lambda: mod.put("b"))
during(lambda: mod.total(), lambda: mod.total())
during(lambda: mod.quiet(1), lambda: mod.total())
print(mod.total())
try:
    mod.fail()
except ValueError as e:
    print(e, mod.total())
sys.stdout = nested = Nested(lambda: mod.add(2) > 1)
mod.put("c")
sys.stdout = real
print(nested.found[0], mod.add(0) > 2)

keys = iter(mod.Keys())
print(next(keys))
for call in (lambda: mod.put("d"), lambda: print(mod.total())):
    try:
        call()
    except RuntimeError as e:
        print(e)
print(list(keys))
mod.put("d")
half = iter(mod.Keys())
next(half)
del half
mod.put("e")
"""


def test_a_call_inside_a_call_that_changes_a_module_value_does_not_reach_that_value(tmp_path: Path) -> None:
    assert module_output(NESTED, NESTED_CALLS, tmp_path).splitlines() == [
        "Already borrowed 1",
        "Already mutably borrowed 1",
        "7 1",
        "Already borrowed 1",
        "1 1",
        "1 1",
        "total",
        "1",
        "total",
        "fail 2",
        "True True",
        "3",
        "Already borrowed",
        "total",
        "3",
        "[4, 5]",
        "put d",
        "put e",
    ]


UNDECLARED = """table: dict[str, int] = {}


def put(key: str) -> None:
    table[key] = 1
"""


def test_a_module_value_stays_read_only_where_the_function_does_not_name_it() -> None:
    with pytest.raises(CompileError, match="`put` changes the module value `table`"):
        driver.extension_code(UNDECLARED, "mod")


def test_a_call_that_reaches_no_changed_module_value_takes_no_flag() -> None:
    code, _ = driver.extension_code(NESTED, "mod")
    parts = [code.text.split(f"static PyObject *tt_py_tt_fn_{name}(")[1] for name in ("quiet", "add")]
    quiet, add = (part.split("\n}")[0] for part in parts)
    assert "tt_py_take" not in quiet
    assert add.count("tt_py_used[") == 2


def test_a_module_value_no_function_changes_is_read_without_a_flag(tmp_path: Path) -> None:
    source = "SIZES = [1, 2]\n\n\ndef size(i: int) -> int:\n    return SIZES[i]\n"
    code, _ = driver.extension_code(source, "mod")
    assert "tt_py_used" not in code.text
    assert module_output(source, reported(["print(mod.size(1))", "mod.size(2)"]), tmp_path) == (
        "2\nIndexError list index out of range\n"
    )


SHARES = """from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction


@dataclass
class Share:
    name: str
    part: Fraction

    def __mul__(self, other: int | Fraction) -> Share:
        return Share(self.name, self.part * other)


def total(xs: list[Fraction]) -> Fraction:
    return sum(xs, Fraction(0))


def half(x: Fraction) -> Fraction:
    return x / 2


def maybe(x: Fraction | None = None) -> Fraction | None:
    return None if x is None else -x


def counted(xs: list[Fraction]) -> dict[Fraction, int]:
    found: dict[Fraction, int] = {}
    for x in xs:
        found[x] = found.get(x, 0) + 1
    return found
"""

SHARED = """from fractions import Fraction as F

import mod

print(mod.total([F(1, 2), F(1, 3)]), repr(mod.half(F(3, 4))), mod.maybe(), mod.maybe(F(1, 2)))
print(mod.counted([F(1, 2), F(2, 4), F(1)]))
share = mod.Share("a", F(1, 3))
print(share, share * 2, share * F(1, 2), share == mod.Share("a", F(1, 3)))
share.part = F(5)
print(share.part, type(share.part) is F)
"""


def test_a_fraction_crosses_as_the_class_of_the_standard_library(tmp_path: Path) -> None:
    got, want = both(tmp_path, SHARES, SHARED)
    assert got == want
    calls = ["mod.half(1)", "mod.half(F(1, 2**70))", "mod.total([F(1), 2])"]
    text = module_output(SHARES, "from fractions import Fraction as F\n" + reported(calls), tmp_path)
    assert text.splitlines() == [
        "TypeError half() argument 'x' must be Fraction, not int",
        "OverflowError int too big to convert",
        "TypeError total() argument 'xs' item 1 must be Fraction, not int",
    ]


def test_the_stub_names_the_fraction_of_the_standard_library() -> None:
    text = driver.extension_code(SHARES, "mod")[1]
    assert text.startswith("from fractions import Fraction\n")
    assert "class Fraction" not in text
    assert "def half(x: Fraction) -> Fraction: ..." in text


NODES = """from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Node:
    n: int
    after: Node | None
    children: list[Node]

    def each(self) -> Iterator[int]:
        for child in self.children:
            yield child.n
"""
IN_ITSELF = """import mod

node, other = mod.Node(1, None, []), mod.Node(2, None, [])
node.after = node
print(node.after.n)
node.children = [other, node]
print([c.n for c in node.children])
node.after = None
steps = node.each()
print(next(steps))
try:
    node.children = ["x"]
except TypeError as e:
    print(type(e).__name__)
"""
HELD = """try:
    node.children = [node]
except RuntimeError as e:
    print(e)
print([c.n for c in node.children])
"""


def test_a_field_takes_a_copy_of_the_object_it_belongs_to(tmp_path: Path) -> None:
    assert sanitized_lines(NODES, IN_ITSELF + HELD, tmp_path) == [
        "1",
        "[2, 1]",
        "2",
        "TypeError",
        "Already borrowed",
        "[2, 1]",
    ]


EMPTY_FROZEN_SETS = """from dataclasses import dataclass


@dataclass
class Member:
    name: str
    tags: frozenset[str] = frozenset()


def both(a: frozenset[int] = frozenset(), b: set[int] = set()) -> int:
    return len(a) + len(b)
"""


def test_an_empty_frozenset_is_a_default(tmp_path: Path) -> None:
    calls = "import mod\n\nprint(mod.Member('a'), mod.Member('b', frozenset('x')), mod.both(), mod.both(b={1}))\n"
    got, want = both(tmp_path, EMPTY_FROZEN_SETS, calls)
    assert got == want


FROZEN_DEFAULTS = """WORDS: frozenset[str] = frozenset({"a", "b"})
MORE = frozenset(["a", "b"])
PAIRS: tuple[tuple[str, int], ...] = (("a", 1),)
NUMS: tuple[str, ...] = ("x", "y")
AT = frozenset({(1, "x"), (2, "y")})


def one(s: str, words: frozenset[str] = WORDS) -> bool:
    return s in words


def two(s: str, words: frozenset[str] = MORE) -> bool:
    return s in words


def three(pairs: tuple[tuple[str, int], ...] = PAIRS, nums: tuple[str, ...] = NUMS) -> int:
    return len(pairs) + len(nums)


def four(words: frozenset[str] = frozenset({"q"}), other: frozenset[str] | None = None) -> str:
    return " ".join(sorted(words)) + str(other is None)


def five(nums: frozenset[int] = frozenset({9, 1, 17, 25, 33, 3, 4, 100}), at: frozenset[tuple[int, str]] = AT) -> str:
    return f"{nums} {sorted(at)}"


def six(nums: frozenset[int] | None = frozenset([9, 1, 17, 25, 33, 3, 4, 100])) -> str:
    return f"{nums}"


class Box:
    def __init__(self, names: frozenset[str] = WORDS, *, more: frozenset[str] | int = WORDS) -> None:
        self.names: frozenset[str] = names
        self.more: frozenset[str] | int = more

    def has(self, x: str, also: frozenset[str] = MORE) -> bool:
        return x in self.names and x in also and (isinstance(self.more, int) or x in self.more)
"""
FROZEN_CALLS = """import mod

print(mod.one("a"), mod.one("c"), mod.one("c", frozenset("c")), mod.two("b"), mod.three(), mod.four())
print(mod.four(frozenset("z"), frozenset()))
print(mod.five(), mod.five(frozenset({1})), mod.six(), mod.six(None))
for _ in range(1000):
    mod.four()
b = mod.Box()
print(b.has("a"), b.has("c"), mod.Box(frozenset("c"), more=3).has("c", frozenset("c")), sorted(b.names))
"""


def test_a_frozenset_of_constants_is_a_default(tmp_path: Path) -> None:
    got, want = both(tmp_path, FROZEN_DEFAULTS, FROZEN_CALLS)
    assert got == want
    assert sanitized_lines(FROZEN_DEFAULTS, FROZEN_CALLS, tmp_path) == want.splitlines()
