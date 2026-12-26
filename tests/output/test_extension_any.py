from pathlib import Path

from support.native import both, build_extension, reported

MODULE = """import copy
from typing import Any, Self

from typethon import inout


class Store:
    def __init__(self, first: Any = None) -> None:
        self.held: dict[str, Any] = {"first": copy.deepcopy(first)}

    def put(self: inout[Self], key: str, value: Any) -> Any:
        self.held[key] = copy.deepcopy(value)
        return copy.deepcopy(value)

    def dump(self) -> dict[str, Any]:
        return copy.deepcopy(self.held)


def same(value: Any) -> Any:
    return copy.deepcopy(value)


def kinds(values: list[Any]) -> list[str]:
    return [type(v).__name__ for v in values]


def maybe(value: Any, key: str) -> Any:
    return value.get(key)


def visit(value: Any, step: Callable[[Any], Any]) -> list[Any]:
    return [step(v) for v in value]
""".replace("from typing import Any, Self", "from collections.abc import Callable\nfrom typing import Any, Self")

CALLS = """import mod

big = 10 ** 30
items = [1, 2.5, -0.0, 1e300, True, None, "é\\n\\"\\u2028"]
held = {"a": items, "b": {}, "": [[], {"c": [{}]}], "n": big, "m": -big}
print(mod.same(held) == held, repr(mod.same(held)) == repr(held))
for v in (None, True, 0, 2 ** 63, -(2 ** 63), 1e16, float("inf"), float("nan"), "", "\\0", [], {}, (), (1, ("a", [2]))):
    print(repr(mod.same(v)), type(mod.same(v)).__name__)
s = mod.Store([1])
print(s.put("k", {"x": [1]}), s.dump(), s.held)
s.dump()["k"]["x"].append(2)
print(s.dump(), mod.Store().dump())
print(mod.kinds([1, "a", None, [], {}, 1.5, False]), mod.maybe({"a": [1]}, "a"), mod.maybe({}, "b"))
print(mod.visit([1, "a"], lambda v: {"got": v}))
deep = []
for _ in range(300):
    deep = [deep]
print(mod.same(deep) == deep, mod.same({1: 2, None: 3, "a": [{False: 1}]}))
for _ in range(2000):
    mod.same(held)
"""

WRONG = [
    "mod.same((1, {2}))",
    "mod.same([1, {'a': {1}}])",
    "mod.same({1.5: 2})",
    "mod.visit([1], lambda v: object())",
    "mod.same('\\ud800')",
]
REFUSED = """TypeError same() argument 'value' item 1 must be a JSON value, not set
TypeError same() argument 'value' item 1 value of key 'a' must be a JSON value, not set
TypeError same() argument 'value' key 1.5 must be str, not float
TypeError result of <lambda>() must be a JSON value, not object; change what it returns, or the type in the Callable
UnicodeEncodeError 'utf-8' codec can't encode character '\\ud800' in position 0: surrogates not allowed
"""


APART = """import mod


class Apart(str):
    __hash__ = object.__hash__

    def __eq__(self, other):
        return self is other


class Odd(int):
    __hash__ = int.__hash__

    def __eq__(self, other):
        return self is other


for given in ({Apart("a"): 1, Apart("a"): 2}, {"in": {Odd(7): "x", Odd(7): "y"}}):
    try:
        print(mod.same(given))
    except TypeError as e:
        print(e)
"""
MERGED = """same() argument 'value' key 'a' must be str, not Apart equal to another key
same() argument 'value' value of key 'in' key 7 must be int, not Odd equal to another key
"""


def test_keys_that_would_become_one_key_of_a_json_value_are_refused(tmp_path: Path) -> None:
    got, _ = both(tmp_path, MODULE, APART)
    assert got == MERGED


def test_a_json_value_crosses_into_python_and_back(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, CALLS)
    assert got == want


def test_a_value_json_cannot_hold_is_refused_by_place(tmp_path: Path) -> None:
    got, _ = both(tmp_path, MODULE, reported(WRONG))
    assert got == REFUSED


def test_the_stub_says_any(tmp_path: Path) -> None:
    build_extension(MODULE, tmp_path)
    stub = (tmp_path / "mod.pyi").read_text()
    assert "from typing import Any" in stub
    assert "def same(value: Any) -> Any: ..." in stub


VALIDATED = """from typing import Any

from pydantic import BaseModel, field_validator


class Item(BaseModel):
    count: int

    @field_validator("count", mode="before")
    @classmethod
    def whole(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("must be a whole number")
        return value


def total(items: list[Item]) -> int:
    return sum(item.count for item in items)
"""
CHECKED = """import mod

print(mod.total([mod.Item(count=2), mod.Item(count="3")]))
try:
    mod.Item(count=True)
except ValueError as e:
    print(str(e).splitlines()[:2])
"""


def test_a_validator_that_takes_any_stays_in_the_module(tmp_path: Path) -> None:
    got, want = both(tmp_path, VALIDATED, CHECKED)
    assert got == want
