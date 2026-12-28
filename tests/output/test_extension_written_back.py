from pathlib import Path

import pytest
from support.native import both

VALUES = """from datetime import date, timedelta
from fractions import Fraction
from uuid import UUID

from typethon import inout


def ids(xs: inout[list[UUID]], n: UUID) -> None:
    xs.append(n)


def parts(xs: inout[list[Fraction]]) -> None:
    xs.append(Fraction(1, 3))


def spans(xs: inout[list[timedelta]]) -> None:
    xs.append(timedelta(1))


def days(d: inout[dict[str, date]], day: date) -> None:
    d["new"] = day


def rates(d: inout[dict[str, float]]) -> None:
    d["new"] = 0.5


def numbers(xs: inout[set[int]]) -> None:
    xs.add(-7)


def whole(xs: inout[list[int]]) -> None:
    xs.append(1)


def raw(xs: inout[list[bytes]]) -> None:
    xs.append(b"z")


def pairs(xs: inout[list[tuple[int, float]]]) -> None:
    xs.append((1, 1.0))
"""
VALUES_CALLER = """from datetime import date, timedelta
from enum import IntEnum
from fractions import Fraction
from uuid import UUID

import mod


class Level(IntEnum):
    LOW = 3


def kept(name, call, xs, *more):
    was = list(xs)
    call(xs, *more)
    now = list(xs)
    print(name, [a is b for a, b in zip(was, now)], len(now))


big = int("123456789012")
kept("uuid", mod.ids, [UUID(int=1), UUID(int=2)], UUID(int=3))
kept("fraction", mod.parts, [Fraction(1, 2), Fraction(5)])
kept("timedelta", mod.spans, [timedelta(3), timedelta(0, 5)])
kept("list int", mod.whole, [big, Level.LOW, 5])
kept("bytes", mod.raw, [bytes([1, 2, 3])])
kept("pairs", mod.pairs, [(big, 0.5), (1, float("nan"))])
pair = [(1, 2)]
mod.pairs(pair)
print("pair", pair)
d = {"a": date(2020, 1, 1), "b": date(2021, 1, 1)}
a = d["a"]
mod.days(d, date(2022, 1, 1))
print("date", d["a"] is a, d)
d = {"a": 1, "b": 2.0}
mod.rates(d)
print("rates", d, [type(v).__name__ for v in d.values()])
xs = {big, 2}
one = next(x for x in xs if x == big)
mod.numbers(xs)
print("set", any(x is one for x in xs), len(xs))
xs = {Level.LOW, 8}
mod.numbers(xs)
print("set enum", sorted(type(x).__name__ for x in xs))
"""
KEYS = """from collections.abc import Callable

from typethon import inout


def look(d: dict[str, int], k: str) -> int:
    return d.get(k, -1)


def has(s: set[str], k: str) -> bool:
    return k in s


def added(s: inout[set[str]]) -> None:
    s.add("new")


def put(d: inout[dict[str, int]]) -> None:
    d["new"] = 1


def bumped(d: inout[dict[str, int]]) -> None:
    for k in list(d):
        d[k] += 1


def put_then(d: inout[dict[str, int]], f: Callable[[], None]) -> None:
    d["new"] = 1
    f()
"""
KEYS_CALLER = """import mod


class Fold(str):
    def __hash__(self):
        return hash(self.lower())

    def __eq__(self, other):
        return str(self).lower() == str(other).lower()


class Strict(str):
    __hash__ = str.__hash__

    def __eq__(self, other):
        if not isinstance(other, Strict):
            raise TypeError("compare a Strict with a Strict")
        return str.__eq__(self, other)


class Never(str):
    __hash__ = str.__hash__

    def __eq__(self, other):
        return self is other


def tried(name, call, *given):
    try:
        print(name, call(*given))
    except Exception as e:
        print(name, type(e).__name__, e)


def kinds(xs):
    return sorted((type(x).__name__, str(x)) for x in xs)


s = {Fold("A"), "b"}
tried("added fold", mod.added, s)
print(kinds(s))
d = {Fold("A"): 1, "b": 2}
tried("put fold", mod.put, d)
print(kinds(d), list(d.values()))
for made in (Strict, Never):
    d = {made("k"): 1, made("m"): 2, "z": 3}
    tried(f"put {made.__name__}", mod.put, d)
    print(kinds(d), list(d.values()))
    d = {made("k"): 1, made("m"): 2, "z": 3}
    tried(f"bumped {made.__name__}", mod.bumped, d)
    print(kinds(d), list(d.values()))
    s = {made("k"), "z"}
    tried(f"added {made.__name__}", mod.added, s)
    print(kinds(s))
    d = {made("k"): 1}
    tried(f"then {made.__name__}", mod.put_then, d, lambda: None)
    print(kinds(d), list(d.values()))
"""


@pytest.mark.parametrize("module, caller", [(VALUES, VALUES_CALLER), (KEYS, KEYS_CALLER)])
def test_an_item_that_did_not_change_stays_the_object_it_was(tmp_path: Path, module: str, caller: str) -> None:
    got, want = both(tmp_path, module, caller)
    assert got == want


NUMBERS = """from typethon import inout


def added(xs: inout[set[int]], n: int) -> int:
    xs.add(n)
    return sum(xs)
"""
NUMBERS_CALLER = """import mod


class Odd(int):
    def __int__(self):
        return 1000


class Raises(int):
    def __int__(self):
        raise KeyError("asked")


for one in (Odd(5), Raises(5), Odd(2**70 // 2**60), True):
    xs = {one, 7}
    print(mod.added(xs, 9), sorted(map(int.__repr__, xs)), any(x is one for x in xs))
"""


def test_an_int_subclass_in_a_set_is_not_asked_for_its_int(tmp_path: Path) -> None:
    got, want = both(tmp_path, NUMBERS, NUMBERS_CALLER)
    assert got == want


UNEQUAL = """from decimal import Decimal

from typethon import inout


def count(d: inout[dict[Decimal, int]], key: Decimal) -> None:
    d[key] = d.get(key, 0) + 1


def grow(xs: inout[list[Decimal]], x: Decimal) -> None:
    xs.append(x)


def add(s: inout[set[Decimal]], x: Decimal) -> None:
    s.add(x)
"""
UNEQUAL_CALLER = """from decimal import Decimal

import mod

nan, other, one = Decimal("NaN"), Decimal("NaN"), Decimal("1.00")
d = {one: 1, nan: 2, other: 4, Decimal(3): 3}
mod.count(d, Decimal(1))
print(d, nan in d, other in d, list(d)[0] is one)
xs = [nan, one]
mod.grow(xs, Decimal(7))
print(xs, xs[0] is nan, xs[1] is one)
s = {nan, other, one}
mod.add(s, Decimal(1))
print(len(s), nan in s, other in s, one in s)
"""


def test_an_item_that_is_not_equal_to_itself_stays_the_same_object(tmp_path: Path) -> None:
    got, want = both(tmp_path, UNEQUAL, UNEQUAL_CALLER)
    assert got == want
