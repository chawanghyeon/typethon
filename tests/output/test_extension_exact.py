from pathlib import Path

from support.native import module_output, reported

TYPES = """from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any, NamedTuple

from typethon import own


class Pair(NamedTuple):
    a: int
    b: str


def number(f: Callable[[], int]) -> str:
    return repr(f())


def real(f: Callable[[], float]) -> str:
    return repr(f())


def text(f: Callable[[], str]) -> str:
    return repr(f())


def reals(f: Callable[[], dict[str, list[float]]]) -> str:
    return repr(f())


def pair(f: Callable[[], tuple[int, str]]) -> str:
    return repr(f())


def day(f: Callable[[], date]) -> str:
    return repr(f())


def path(f: Callable[[], Path]) -> str:
    return repr(f())


def either(f: Callable[[], str | Path]) -> str:
    return str(f())


def union(f: Callable[[], float | int | None]) -> str:
    return repr(f())


def loose(f: Callable[[], Any]) -> str:
    return repr(f())


def same(x: float | int) -> float | int:
    return x


def each(xs: own[list[float | int | str]]) -> list[float | int | str]:
    return xs


def keys(d: dict[str, int]) -> list[str]:
    return list(d)


def tree(d: own[Any]) -> Any:
    return d


def paths(ps: list[Path]) -> int:
    return len(ps)
"""
RETURNED = """import mod
from collections import OrderedDict
from datetime import date, datetime
from pathlib import Path


class Text(str):
    pass


class Whole(int):
    pass


class Place(type(Path())):
    pass


"""
FIXED = "around it, or change the type in the Callable"
OTHER = "change what it returns, or the type in the Callable"


def test_what_a_callback_returns_has_exactly_the_written_type(tmp_path: Path) -> None:
    calls = [
        "mod.number(lambda: True)",
        "mod.number(lambda: Whole(1))",
        "mod.real(lambda: 1)",
        "mod.text(lambda: Text('a'))",
        "mod.reals(lambda: OrderedDict())",
        "mod.reals(lambda: {'a': [1.0, 2]})",
        "mod.pair(lambda: mod.Pair(1, 'a'))",
        "mod.day(lambda: datetime(2020, 1, 2))",
        "mod.path(lambda: Place('a'))",
        "mod.either(lambda: Text('a'))",
        "mod.union(lambda: True)",
        "mod.loose(lambda: [Whole(1)])",
    ]
    kept = [
        "mod.number(lambda: 1)",
        "mod.reals(lambda: {'a': [1.0]})",
        "mod.day(lambda: date(2020, 1, 2))",
        "mod.path(lambda: Path('a'))",
        "mod.either(lambda: Path('a'))",
        "[mod.union(lambda: v) for v in (1, 1.0, None)]",
        "mod.loose(lambda: [1, True, {'a': (1.5, None)}])",
    ]
    shown = "".join(f"print({call})\n" for call in kept)
    assert module_output(TYPES, RETURNED + reported(calls) + shown, tmp_path).splitlines() == [
        f"TypeError result of <lambda>() must be int, not bool; write int(...) {FIXED}",
        f"TypeError result of <lambda>() must be int, not Whole; write int(...) {FIXED}",
        f"TypeError result of <lambda>() must be float, not int; write float(...) {FIXED}",
        f"TypeError result of <lambda>() must be str, not Text; write str(...) {FIXED}",
        "TypeError result of <lambda>() must be dict[str, list[float]], not collections.OrderedDict; "
        f"write dict(...) {FIXED}",
        f"TypeError result of <lambda>() value of key 'a' item 1 must be float, not int; write float(...) {FIXED}",
        f"TypeError result of <lambda>() must be tuple[int, str], not Pair; write tuple(...) {FIXED}",
        f"TypeError result of <lambda>() must be date, not datetime.datetime; {OTHER}",
        f"TypeError result of <lambda>() must be Path, not Place; write Path(...) {FIXED}",
        f"TypeError result of <lambda>() must be str | Path, not Text; {OTHER}",
        f"TypeError result of <lambda>() must be float | int | None, not bool; {OTHER}",
        f"TypeError result of <lambda>() item 0 must be a JSON value, not Whole; {OTHER}",
        "1",
        "{'a': [1.0]}",
        "datetime.date(2020, 1, 2)",
        "PosixPath('a')",
        "a",
        "['1', '1.0', 'None']",
        "[1, True, {'a': (1.5, None)}]",
    ]


UNIONS = """
print(mod.same(1), mod.same(1.0), mod.same(True), mod.same(Whole(3)), mod.each([1, 1.0, "a", Text("b")]))
"""


def test_a_union_holds_the_member_that_is_the_class_of_the_value(tmp_path: Path) -> None:
    calls = reported(["mod.paths(3)", "mod.paths(['a'])"])
    assert module_output(TYPES, RETURNED + UNIONS + calls, tmp_path).splitlines() == [
        "1 1.0 1 3 [1, 1.0, 'a', 'b']",
        "TypeError paths() argument 'ps' must be list[Path], not int",
        "TypeError paths() argument 'ps' item 0 must be Path, not str",
    ]


ORDERED = """
class Odd(OrderedDict):
    def __iter__(self):
        return iter(["other"])


for made in (OrderedDict, Odd):
    d = made(a=1, b=2, c=3, d=4)
    d.move_to_end("a")
    del d["c"]
    d["c"] = 5
    d.move_to_end("c", last=False)
    print(mod.keys(d), mod.tree([d]), mod.keys(made()))
"""


def test_an_ordered_dict_is_read_in_its_own_order(tmp_path: Path) -> None:
    assert (
        module_output(TYPES, RETURNED + ORDERED, tmp_path).splitlines()
        == [
            "['c', 'b', 'd', 'a'] [{'c': 5, 'b': 2, 'd': 4, 'a': 1}] []",
        ]
        * 2
    )
