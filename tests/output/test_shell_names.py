from pathlib import Path

from support.native import both
from support.sanitized_module import sanitized_lines

SIGNED = """import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, NamedTuple

__all__ = ["boxer", "chosen", "clamped", "clamper", "noted", "pairer", "pricer", "stepper", "total"]

if sys.version_info >= (3, 11):
    _STEP = 3
else:
    _STEP = 5

try:
    from decimal import Decimal
except ImportError:
    from fractions import Fraction as Decimal


class _Pair(NamedTuple):
    key: str
    n: int


@dataclass
class Box:
    n: int


Rows = list[_Pair]
_LOW, _HIGH = 2, 9
_FIRST = _LAST = "z"
_MARKS = ["a", "b"]


def _pair(n: int) -> _Pair:
    return _Pair(_LAST * n, n)


def _boxed(n: int) -> Box:
    return Box(n)


def _stepped(n: int, by: int = _STEP) -> int:
    return n + by


def _priced(n: int) -> Decimal:
    return Decimal(n) / 4


def _marked(n: Annotated[int, _MARKS]) -> int:
    return n


def total(rows: Rows) -> int:
    return sum(r.n for r in rows)


def clamped(n: int, low: int = _LOW, high: int = _HIGH) -> int:
    return max(low, min(high, n))


def pairer() -> Callable[[int], _Pair]:
    return _pair


def boxer() -> Callable[[int], Box]:
    return _boxed


def stepper() -> Callable[[int, int], int]:
    return _stepped


def pricer() -> Callable[[int], Decimal]:
    return _priced


def noted() -> Callable[[int], int]:
    return _marked


def chosen(name: str) -> Callable[[list[_Pair]], int] | None:
    return total if name == "total" else None


def clamper() -> Callable[[int, int, int], int]:
    return clamped
"""
CALLER = """import inspect
import typing

import mod

print(mod.pairer()(2), mod.pairer().__annotations__["return"].__name__)
print(mod.boxer()(3), mod.boxer().__annotations__["return"].__name__)
print(mod.stepper()(1), mod.stepper()(1, by=7), inspect.signature(mod.stepper()))
print(mod.pricer()(3), mod.pricer().__annotations__["return"].__name__)
print(typing.get_type_hints(mod.noted(), include_extras=True))
print(mod.chosen("total") is mod.total, mod.total([mod.pairer()(4)]), mod.chosen("x"))
print(mod.clamper()(12), mod.clamped(5, high=4), inspect.signature(mod.clamper()))
"""


def test_each_name_of_a_signature_given_to_python_is_found(tmp_path: Path) -> None:
    got, want = both(tmp_path, SIGNED, CALLER)
    assert got == want


DEFAULTED = """from collections.abc import Callable


def scaled(size: int, by: int = 10) -> int:
    '''Scales.'''
    return size * by


def joined(*words: str, sep: str = "-") -> str:
    return sep.join(words)


def table() -> dict[str, Callable[[int], int]]:
    return {"scaled": scaled}


def whole() -> Callable[[int, int], int]:
    return scaled


def joiner() -> Callable[[str, str], str]:
    return joined


def adder(n: int) -> Callable[[int], int]:
    def add(x: int, by: int = 1) -> int:
        '''Adds.'''
        return x * by + n

    return add
"""
DEFAULTED_CALLER = """import inspect

import mod

given, join, add = mod.table()["scaled"], mod.joiner(), mod.adder(3)
print(given(3), given(3, 2), given(size=3, by=4), join("a", "b"), join("a", "b", "c", sep="+"))
print(add(4), add(4, by=3), mod.adder(5)(1))
for f in (given, join, add):
    print(f.__name__, f.__qualname__, f.__doc__, inspect.signature(f))
print(given is mod.scaled, given is mod.table()["scaled"], given is mod.whole(), join is mod.joined)
try:
    given()
except TypeError as e:
    print(type(e).__name__)
"""


def test_a_function_with_defaults_given_where_fewer_arguments_are_passed_is_itself(tmp_path: Path) -> None:
    got, want = both(tmp_path, DEFAULTED, DEFAULTED_CALLER)
    assert got == want
    assert sanitized_lines(DEFAULTED, DEFAULTED_CALLER, tmp_path / "sanitized") == want.splitlines()


DECORATED = """import functools
from collections.abc import Callable
from typing import ParamSpec

P = ParamSpec("P")


def _doubled(f: Callable[[int], int]) -> Callable[[int], int]:
    def twice(value: int) -> int:
        '''Twice.'''
        return f(value) * 2

    return twice


def _shown(f: Callable[[int], int]) -> Callable[[int], int]:
    @functools.wraps(f)
    def inner(value: int) -> int:
        return f(value) + 1

    return inner


def _raised(by: int) -> Callable[[Callable[P, int]], Callable[P, int]]:
    def deco(f: Callable[P, int]) -> Callable[P, int]:
        def higher(*args: P.args, **kwargs: P.kwargs) -> int:
            return f(*args, **kwargs) + by

        return higher

    return deco


def _told(f: Callable[P, int]) -> Callable[P, int]:
    @functools.wraps(f)
    def telling(*args: P.args, **kwargs: P.kwargs) -> int:
        return f(*args, **kwargs)

    return telling


@_doubled
def scaled(size: int) -> int:
    '''Scales.'''
    return size * 10


@_shown
def raised(size: int) -> int:
    '''Raises.'''
    return size * 100


@_raised(5)
def added(size: int) -> int:
    '''Adds.'''
    return size + 1


@_told
@_doubled
def told(size: int) -> int:
    return size * 3


def table() -> dict[str, Callable[[int], int]]:
    return {"scaled": scaled, "raised": raised, "added": added, "told": told}
"""
DECORATED_CALLER = """import inspect

import mod


def tried(call):
    try:
        print(call())
    except TypeError as e:
        print(type(e).__name__, e)


for name, given in mod.table().items():
    print(name, given(2), given.__name__, given.__qualname__, given.__doc__)
for given in (mod.table()["scaled"], mod.table()["raised"], mod.scaled, mod.raised):
    tried(lambda: given(value=3))
    tried(lambda: given(size=3))
tried(lambda: mod.table()["added"](size=3))
print(inspect.signature(mod.table()["told"]))
"""


def test_a_decorated_function_given_to_python_is_the_wrapper(tmp_path: Path) -> None:
    got, want = both(tmp_path, DECORATED, DECORATED_CALLER)
    assert got == want
