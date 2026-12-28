from pathlib import Path

import pytest
from support.native import both, module_output, reported
from support.sanitized_module import sanitized_lines

from typethon import driver
from typethon.diagnostics.errors import CompileError

SPECIAL = """from __future__ import annotations

from collections.abc import Iterator
from typing import Self

from typethon import inout, own


class Vec:
    def __init__(self, x: int, y: int) -> None:
        self.x: int = x
        self.y: int = y

    def __repr__(self) -> str:
        return f"Vec({self.x}, {self.y})"

    def __str__(self) -> str:
        return f"<{self.x} {self.y}>"

    def __eq__(self, other: Vec) -> bool:
        return self.x == other.x and self.y == other.y

    def __lt__(self, other: Vec) -> bool:
        return self.x < other.x

    def __le__(self, other: Vec) -> bool:
        return self.x <= other.x

    def __bool__(self) -> bool:
        return self.x != 0 or self.y != 0

    def __neg__(self) -> Vec:
        return Vec(-self.x, -self.y)

    def __pos__(self) -> Vec:
        return Vec(self.x, self.y)

    def __invert__(self) -> Vec:
        return Vec(self.y, self.x)

    def __abs__(self) -> int:
        return abs(self.x) + abs(self.y)

    def __int__(self) -> int:
        return self.x

    def __float__(self) -> float:
        return self.x + 0.5

    def __add__(self, other: Vec) -> Vec:
        return Vec(self.x + other.x, self.y + other.y)

    def __sub__(self, other: Vec) -> Vec:
        return Vec(self.x - other.x, self.y - other.y)

    def __mul__(self, n: int) -> Vec:
        return Vec(self.x * n, self.y * n)

    def __rmul__(self, n: int) -> Vec:
        return Vec(n * self.x, n * self.y)

    def __rsub__(self, n: int) -> Vec:
        return Vec(n - self.x, n - self.y)

    def __truediv__(self, n: int) -> float:
        return self.x / n

    def __floordiv__(self, n: int) -> Vec:
        return Vec(self.x // n, self.y // n)

    def __mod__(self, n: int) -> Vec:
        return Vec(self.x % n, self.y % n)

    def __pow__(self, n: int) -> int:
        return self.x**n

    def __rpow__(self, n: int) -> int:
        return n**self.x

    def __matmul__(self, other: Vec) -> int:
        return self.x * other.x + self.y * other.y

    def __and__(self, n: int) -> Vec:
        return Vec(self.x & n, self.y & n)

    def __or__(self, n: int) -> Vec:
        return Vec(self.x | n, self.y | n)

    def __xor__(self, n: int) -> Vec:
        return Vec(self.x ^ n, self.y ^ n)


class Bag:
    def __init__(self, items: own[list[str]]) -> None:
        self.items: list[str] = items
        self.log: list[str] = []

    def __len__(self) -> int:
        return len(self.items)

    def __contains__(self, item: str) -> bool:
        return item in self.items

    def __getitem__(self, i: int) -> str:
        return self.items[i]

    def __setitem__(self: inout[Self], i: int, item: str) -> None:
        self.items[i] = item

    def __delitem__(self: inout[Self], i: int) -> None:
        del self.items[i]

    def __iter__(self) -> Iterator[str]:
        for item in self.items:
            yield item

    def __call__(self: inout[Self], word: str, times: int = 1) -> int:
        self.log.append(word * times)
        return len(self.log)

    def __enter__(self: inout[Self]) -> Self:
        self.log.append("in")
        return self

    def __exit__(self: inout[Self], kind: object, value: object, trace: object) -> None:
        self.log.append("out")


class Row:
    def __init__(self, cells: own[list[int]]) -> None:
        self.cells: list[int] = cells

    def __getitem__(self, i: int) -> int:
        return self.cells[i]

    def __setitem__(self: inout[Self], i: int, cell: int) -> None:
        self.cells[i] = cell


class Rank:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __lt__(self, other: Rank) -> bool:
        return self.n < other.n

    def __bytes__(self) -> bytes:
        return bytes([self.n]) * 2
"""

SPECIAL_CALLS = """import mod

a, b = mod.Vec(3, 4), mod.Vec(5, -6)
print(repr(a), str(a), f"{a}", [a, b], a == b, a != b, a == mod.Vec(3, 4), a != mod.Vec(3, 4))
print(a < b, a <= b, a > b, a >= b, sorted([b, a]), max(a, b), bool(a), bool(mod.Vec(0, 0)))
print(-a, +a, ~a, abs(b), int(a), float(a), a + b, a - b, a * 3, 3 * a, 10 - a, a / 2, b // 2, b % 4)
print(a**2, 2**a, a @ b, a & 1, a | 8, a ^ 1)
a += b
a *= 2
print(a, type(a).__name__)
print(mod.Vec.__hash__, mod.Vec.__add__(a, b), a.__repr__(), a.__eq__(b))

bag = mod.Bag(["x", "y", "z"])
print(len(bag), "x" in bag, "w" in bag, bag[0], bag[-1], list(bag), [s + "!" for s in bag])
bag[1] = "Y"
del bag[0]
print(list(bag), bag("a"), bag("b", 2), bag(word="c", times=3), bag.log)
with bag as same:
    print(same is bag, bag.log)
print(bag.log)
try:
    with bag:
        raise KeyError("inside")
except KeyError as e:
    print("caught", e, bag.log)
first = iter(bag)
print(next(first), next(first), next(first, "end"), next(first, "end"), iter(first) is first)

row = mod.Row([1, 2, 3])
row[0] = 7
print(list(row), 3 in row, 9 in row)
low, high = mod.Rank(1), mod.Rank(2)
print(bytes(low), high.__bytes__())
print(low < high, low > high, low == low, low == high, low != high, len({low, high, low}))
for call in (lambda: bag[9], lambda: hash(a), lambda: a // 0, lambda: row.__delitem__(0), lambda: bag.gone):
    try:
        call()
    except Exception as e:
        print(type(e).__name__)
try:
    del row[0]
except (AttributeError, TypeError) as e:
    print(type(e).__name__)
"""


def test_python_calls_each_special_method_of_a_class(tmp_path: Path) -> None:
    got, want = both(tmp_path, SPECIAL, SPECIAL_CALLS)
    assert got == want


UNFIT_CALLS = """from dataclasses import dataclass

import mod


@dataclass
class Other:
    n: int

    def __radd__(self, other):
        return ("radd", str(other), self.n)

    def __eq__(self, other):
        return isinstance(other, mod.Vec)

    def __gt__(self, other):
        return True


a, bag = mod.Vec(1, 2), mod.Bag(["x"])
print(a == 1, a != 1, 1 == a, a == None, a in [1, "a", a], a == Other(1), a < Other(1), a + Other(3))
print(a.__add__(1), a.__eq__(1), a.__lt__("x"))
calls = [
    lambda: a + 1, lambda: 1 + a, lambda: a * 1.5, lambda: "x" * a, lambda: a < 1, lambda: a**"x", lambda: pow(a, 2, 3),
    lambda: bag["x"], lambda: "x" + bag, lambda: 1 in bag, lambda: bag(1), lambda: bag(), lambda: len(a),
    lambda: a.__exit__, lambda: iter(a), lambda: a[0], lambda: a(),
]
for call in calls:
    try:
        print(call())
    except Exception as e:
        print(type(e).__name__, e)
"""


def test_an_operand_a_method_does_not_take_is_left_to_the_other_operand(tmp_path: Path) -> None:
    lines = module_output(SPECIAL, UNFIT_CALLS, tmp_path).splitlines()
    assert lines[:2] == [
        "False True False False True True True ('radd', '<1 2>', 3)",
        "NotImplemented NotImplemented NotImplemented",
    ]
    assert lines[2:5] == [
        "TypeError unsupported operand type(s) for +: 'Vec' and 'int'",
        "TypeError unsupported operand type(s) for +: 'int' and 'Vec'",
        "TypeError unsupported operand type(s) for *: 'Vec' and 'float'",
    ]
    assert lines[6] == "TypeError '<' not supported between instances of 'Vec' and 'int'"
    assert [line.split()[0] for line in lines[2:]] == [*(["TypeError"] * 13), "AttributeError", *(["TypeError"] * 3)]


REENTRANT = """import sys

import mod


class Seen:
    def __init__(self, call):
        self.call, self.texts = call, []

    def write(self, text):
        try:
            self.call()
        except RuntimeError as e:
            self.texts.append(str(e))
        return len(text)


box = mod.Box([1, 2])
real = sys.stdout
for call in (lambda: box[0], lambda: len(box), lambda: box.items):
    sys.stdout = seen = Seen(call)
    box[0] = 5
    sys.stdout = real
    print(set(seen.texts))
walk = iter(box)
print(next(walk))
for change in (lambda: box.__setitem__(0, 9), lambda: setattr(box, "items", [])):
    try:
        change()
    except RuntimeError as e:
        print(e)
print(len(box), next(walk), next(walk, "end"))
box[0] = 6
other = iter(box)
print(next(other))
del other
box[0] = 7
print(box.items)
"""

BOX = """from collections.abc import Iterator
from typing import Self

from typethon import inout, own


class Box:
    def __init__(self, items: own[list[int]]) -> None:
        self.items: list[int] = items

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, i: int) -> int:
        return self.items[i]

    def __setitem__(self: inout[Self], i: int, item: int) -> None:
        print("set", i)
        self.items[i] = item

    def __iter__(self) -> Iterator[int]:
        for item in self.items:
            yield item
"""


def test_an_object_a_special_method_changes_or_an_iterator_reads_is_not_changed_meanwhile(tmp_path: Path) -> None:
    got = module_output(BOX, REENTRANT, tmp_path)
    assert got.splitlines() == [
        *(["{'Already mutably borrowed'}"] * 3),
        "5",
        "Already borrowed",
        "Already borrowed",
        "2 2 end",
        "set 0",
        "6",
        "set 0",
        "[7, 2]",
    ]


DECK = """from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from typethon import own


@dataclass
class Card:
    name: str
    tags: list[str]


class Deck:
    def __init__(self, cards: own[list[Card]]) -> None:
        self.cards: list[Card] = cards

    def __iter__(self) -> Iterator[Card]:
        for card in self.cards:
            yield card
"""

DEALT = """from mod import Card, Deck

deck = Deck([Card("ace", ["high"]), Card("two", [])])
print([card.name for card in deck], list(deck) == [Card("ace", ["high"]), Card("two", [])], list(Deck([])))
cards = iter(deck)
print(iter(cards) is cards, next(cards), next(cards).tags, next(cards, "end"), next(cards, "end"))
del deck
print(next(iter(Deck([Card("one", ["a"])]))))
"""


def test_python_walks_the_objects_a_class_holds_in_a_list(tmp_path: Path) -> None:
    assert module_output(DECK, DEALT, tmp_path).splitlines() == [
        "['ace', 'two'] True []",
        "True Card(name='ace', tags=['high']) [] end end",
        "Card(name='one', tags=['a'])",
    ]


GENERATED = """from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Money:
    cents: int

    def __str__(self) -> str:
        return f"{self.cents // 100}.{self.cents % 100:02}"

    def __add__(self, other: Money) -> Money:
        return Money(self.cents + other.cents)


@dataclass(frozen=True)
class Key:
    name: str
    n: int

    def __repr__(self) -> str:
        return f"{self.name}#{self.n}"


@dataclass
class Order:
    key: Key
    total: Money
"""

GENERATED_CALLS = """import mod

m, k = mod.Money(1250), mod.Key("a", 1)
print(m, repr(m), m + mod.Money(5), m == mod.Money(1250), m == 1250, m != 1250, mod.Money.__hash__)
print(k, [k], hash(k) == hash(mod.Key("a", 1)), {k: 1}[mod.Key("a", 1)], k == mod.Key("a", 2))
print(mod.Order(k, m), mod.Order(k, m) == mod.Order(k, mod.Money(1250)))
"""


def test_the_methods_a_dataclass_writes_and_the_ones_it_is_given_work_together(tmp_path: Path) -> None:
    got, want = both(tmp_path, GENERATED, GENERATED_CALLS)
    assert got == want


RAISING = """from collections.abc import Iterator


class Odd:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __len__(self) -> int:
        return self.n

    def __bool__(self) -> bool:
        raise ValueError("no truth")

    def __repr__(self) -> str:
        raise KeyError("no text")

    def __contains__(self, item: int) -> bool:
        return 10 // item == self.n

    def __iter__(self) -> Iterator[int]:
        for i in range(3):
            if i == 2:
                raise RuntimeError("stopped")
            yield i
"""


def test_an_exception_of_a_special_method_reaches_python(tmp_path: Path) -> None:
    calls = ["odd = mod.Odd(-1)", "len(odd)", "bool(odd)", "repr(odd)", "0 in odd", "print(5 in mod.Odd(2))"]
    calls += ["seen = []", "seen.extend(mod.Odd(1))", "print([x for x in mod.Odd(1)])"]
    got, want = both(tmp_path, RAISING, reported(calls))
    assert got == want


FINALIZED = """class Held:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __del__(self) -> None:
        print("gone", self.n)


def held() -> int:
    return Held(1).n
"""


def test_a_class_with_a_finalizer_stays_inside_the_module(tmp_path: Path) -> None:
    with pytest.raises(CompileError, match="`__del__` would run for every copy"):
        driver.extension_code(FINALIZED, "mod")
    assert module_output(f'__all__ = ["held"]\n\n\n{FINALIZED}', "import mod\n\nprint(mod.held())\n", tmp_path) == (
        "gone 1\n1\n"
    )


FORMATTED = """from __future__ import annotations


class Length:
    def __init__(self, metres: float) -> None:
        self.metres: float = metres

    def __repr__(self) -> str:
        return f"Length({self.metres})"

    def __format__(self, spec: str) -> str:
        return f"{self.metres:{spec or '.1f'}} m"

    def __round__(self, ndigits: int | None = None) -> Length:
        return Length(round(self.metres, ndigits or 0))

    def __floor__(self) -> int:
        return int(self.metres // 1)

    def __ceil__(self) -> int:
        return -int(-self.metres // 1)

    def __trunc__(self) -> int:
        return int(self.metres)

    def __divmod__(self, other: Length) -> tuple[int, float]:
        return int(self.metres // other.metres), self.metres % other.metres
"""
FORMATTED_CALLS = """import math
import mod

length = mod.Length(12.345)
print(f"{length:.2f}", f"{length}", format(length, "8.1f"), "{:.0f}".format(length))
print(round(length, 1), round(length), math.floor(length), math.ceil(length), math.trunc(length))
print(divmod(length, mod.Length(5.0)))
"""


def test_the_methods_python_looks_up_by_name_are_called(tmp_path: Path) -> None:
    got, want = both(tmp_path, FORMATTED, FORMATTED_CALLS)
    assert got == want


UPDATED = """from typing import Self

from typethon import inout


class Tally:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __add__(self, k: int) -> "Tally":
        return Tally(self.n + k)

    def __iadd__(self: inout[Self], k: int) -> Self:
        self.n += k * 10
        return self

    def __isub__(self: inout[Self], k: int) -> Self:
        if k > self.n:
            raise ValueError("too few")
        self.n -= k
        return self

    def __ipow__(self: inout[Self], k: int) -> Self:
        self.n = self.n**k
        return self
"""

UPDATED_CALLS = """import mod

a = mod.Tally(1)
same = a
a += 2
print(same is a, a.n)
a -= 1
a **= 2
print(same is a, a.n, (a + 1).n)
print(a.__iadd__(1) is a, a.n)
held = [a]
held[0] += 1
print(held[0] is a, a.n)
try:
    a -= 100000
except ValueError as e:
    print(e, a.n)
"""


def test_python_changes_an_object_through_its_in_place_operators(tmp_path: Path) -> None:
    got, want = both(tmp_path, UPDATED, UPDATED_CALLS)
    assert got == want


STEPPED = """from typing import Self

from typethon import inout


class Countdown:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> int:
        if self.n == 0:
            raise StopIteration
        self.n -= 1
        return self.n


class Reader:
    def __init__(self) -> None:
        self.at: int = 0

    def __next__(self: inout[Self]) -> str:
        if self.at == 2:
            raise ValueError("torn")
        self.at += 1
        return "ab"[self.at - 1]
"""

STEPPED_CALLS = """import mod

c = mod.Countdown(3)
print(iter(c) is c, next(c), list(c), next(c, "none"))
print([x * 2 for x in mod.Countdown(4)], sum(mod.Countdown(5)))
try:
    next(c)
except StopIteration:
    print("end")
r = mod.Reader()
print(next(r), r.__next__())
try:
    next(r)
except ValueError as e:
    print(e, r.at)
try:
    iter(mod.Reader())
except TypeError:
    print("no iter")
"""


def test_python_steps_through_an_object_with_a_next_method(tmp_path: Path) -> None:
    got, want = both(tmp_path, STEPPED, STEPPED_CALLS)
    assert got == want


RESULTED = """from collections.abc import Generator, Iterator

__all__ = ["words"]


def upto(n: int) -> Generator[int, None, list[str]]:
    yield from range(n)
    return [str(n)]


def words(n: int) -> list[str]:
    found: list[str] = []
    for _ in range(2):
        for k in counted(n):
            found.append(str(k))
    return found


def counted(n: int) -> Iterator[int]:
    ends = yield from upto(n)
    yield len(ends)
"""


def test_a_module_reads_what_a_generator_returned(tmp_path: Path) -> None:
    got, want = both(tmp_path, RESULTED, "import mod\nprint(mod.words(3))\n")
    assert got == want


BY_NAME = """from collections.abc import Iterator
from dataclasses import dataclass


class Track:
    def __init__(self, stops: list[str]) -> None:
        self.stops: list[str] = stops.copy()

    def __iter__(self) -> Iterator[str]:
        for stop in self.stops:
            yield stop

    def __reversed__(self) -> Iterator[str]:
        for i in range(len(self.stops) - 1, -1, -1):
            yield self.stops[i] + "'"

    def __call__(self, times: int) -> Iterator[str]:
        for stop in self.stops:
            yield stop * times


class Version:
    def __init__(self, major: int, minor: int) -> None:
        self.major: int = major
        self.minor: int = minor

    def __repr__(self) -> str:
        return f"v{self.major}.{self.minor}"

    def __replace__(self, *, major: int | None = None, minor: int | None = None) -> "Version":
        return Version(self.major if major is None else major, self.minor if minor is None else minor)


@dataclass
class Page:
    number: int

    def __replace__(self, *, number: int) -> "Page":
        return Page(number + 100)
"""
BY_NAME_CALLER = """import mod

t = mod.Track(["x", "y", "z"])
print(list(t), list(reversed(t)), next(t.__reversed__()), list(t(2)))
v = mod.Version(3, 4)
print(v.__replace__(major=9), v.__replace__(minor=1), v)
print(mod.Page(1).__replace__(number=2))
"""


def test_reversed_replace_and_a_call_that_yields_reach_python(tmp_path: Path) -> None:
    got, want = both(tmp_path, BY_NAME, BY_NAME_CALLER)
    assert got == want


ORDERED = """from dataclasses import dataclass


@dataclass(order=True)
class Version:
    major: int
    minor: int = 0


@dataclass(order=True, frozen=True)
class Tag:
    name: str
    at: tuple[int, float]
"""

ORDERED_CALLS = """import mod

a, b, t = mod.Version(1, 2), mod.Version(1, 3), mod.Tag("a", (1, 0.5))
for name in ("__lt__", "__le__", "__gt__", "__ge__"):
    print(name, [getattr(x, name)(y) for x, y in ((a, b), (b, a), (a, a), (a, 3), (a, t), (t, t))])
print(a < b, a > b, a <= b, a >= b, max(a, b), sorted([b, a], reverse=True))
for test in (lambda: a > 3, lambda: 3 >= a, lambda: a >= t):
    try:
        print(test())
    except TypeError as e:
        print(e)
"""


def test_each_order_of_a_dataclass_answers_when_called_by_its_name(tmp_path: Path) -> None:
    got, want = both(tmp_path, ORDERED, ORDERED_CALLS)
    assert got == want


AGAIN = """from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int = 2
    after: Point | None = None


class Counter:
    def __init__(self, start: int, call: Callable[[int], int]) -> None:
        print("starts", start)
        self.n: int = call(start)
        self.names: list[str] = [str(start)]
"""
AGAIN_CALLS = """import mod


def tried(call, *given, **named):
    try:
        print(call(*given, **named))
    except (TypeError, ValueError) as e:
        print(type(e).__name__, e)


p = mod.Point(1, 5)
tried(p.__init__, 7)
print(p)
tried(p.__init__, 8, after=mod.Point(3))
print(p)
tried(p.__init__)
tried(p.__init__, "x", "y", "z", 1)
tried(p.__init__, 1, x=2)
c = mod.Counter(1, abs)
tried(mod.Counter.__init__, c, 9, lambda n: n * 2)
print(c.n, c.names)
tried(c.__init__, 4, lambda n: int("x"))
"""


def test_calling_init_again_sets_the_fields_again(tmp_path: Path) -> None:
    got, want = both(tmp_path, AGAIN, AGAIN_CALLS)
    assert got == want
    assert sanitized_lines(AGAIN, AGAIN_CALLS, tmp_path / "again") == want.splitlines()
