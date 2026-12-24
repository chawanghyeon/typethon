import io
import pprint
import sys
from collections import ChainMap, Counter, OrderedDict, defaultdict, deque
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from pprint import pformat, pp
from typing import Any, NamedTuple

WORDS = "The quick brown fox jumps over the lazy dog, and then it sleeps under the old oak tree"


class Color(Enum):
    RED = 1
    BLUE = 2


class Level(IntEnum):
    LOW = 1
    HIGH = 2


class Point(NamedTuple):
    x: int
    y: int


@dataclass
class Item:
    name: str
    price: float
    tags: list[str] = field(default_factory=list)
    secret: str = field(default="hidden", repr=False)


@dataclass
class Order:
    number: int
    items: list[Item]
    note: str | None = None
    color: Color = Color.RED


@dataclass
class Tree:
    label: str
    children: list["Tree"]


class Plain:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __repr__(self) -> str:
        return f"<Plain number {self.n}>"


def order() -> Order:
    lamp = Item("a rather long lamp name", 12.5, ["home", "light", "second hand", "blue"])
    return Order(17, [lamp, Item("pen", 0.75)], "leave the parcel with the neighbour", Color.BLUE)


def refused(indent: int, width: int, depth: int | None) -> str:
    try:
        return pformat([1], indent=indent, width=width, depth=depth)
    except ValueError as e:
        return f"ValueError: {e}"


def plain_values() -> None:
    pprint.pprint(5)
    pprint.pprint("short")
    pprint.pprint([])
    pprint.pprint({"b": 1, "a": 2})
    pp({"b": 1, "a": 2})
    pprint.pprint((1,))
    pprint.pprint((1, "two", 3.0, True))
    pprint.pprint([-1234567, 1000, 12], underscore_numbers=True)
    pprint.pprint(b"abc")


def nested() -> None:
    table = {f"key {i}": list(range(i, i + 12)) for i in (3, 1, 2)}
    pprint.pprint(table)
    pprint.pprint(table, width=50, compact=True)
    pprint.pprint(table, indent=4, width=30, depth=1)
    pp(table, width=60, compact=True, indent=2)
    pprint.pprint([[[[1]]], [[[2, 3]]], []], depth=2)
    pprint.pprint({"deep": {"deeper": {"deepest": [1, 2, 3]}}}, depth=2)
    pprint.pprint([(i, "x" * i) for i in range(12)], width=40)
    pprint.pprint(((1, 2), ("a" * 30, "b" * 30), "c" * 20), width=40)
    pprint.pprint(("only one item that is long enough to be split " * 2,), width=40)
    pprint.pprint(list(range(100, 130)), indent=3, compact=True)
    pprint.pprint({(2, "b"): "x" * 30, (1, "a"): "y" * 30, (1, "B"): "z" * 30}, width=50)


def texts() -> None:
    pprint.pprint(WORDS, width=30)
    pprint.pprint([WORDS, "short"], width=30)
    pprint.pprint({"text": WORDS, "lines": "one\ntwo\n\nthree four five six seven eight\n"}, width=30)
    pprint.pprint("supercalifragilisticexpialidocious", width=10)
    pprint.pprint(bytes(range(40)), width=40)
    pprint.pprint([b"0123456789" * 3], width=24)
    print(pformat("", width=1), pformat([""], width=1), pformat("a b", width=2))


def objects() -> None:
    pprint.pprint(order())
    pprint.pprint(order(), width=40)
    pprint.pprint([Item("pen", 1.5), Item("cup", 3.0)], indent=2, width=44)
    pprint.pprint(Tree("root", [Tree("left " * 5, []), Tree("right " * 5, [Tree("leaf", [])])]))
    pprint.pprint([Point(1, 2), Point(3, 4)], width=20)
    pprint.pprint([Plain(1), Plain(2)], width=20)
    pprint.pprint({Level.HIGH: "x" * 40, Level.LOW: "y" * 40})
    pprint.pprint([Color.RED, Color.BLUE], width=10)


def groups() -> None:
    pprint.pprint({3, 1, 2})
    pprint.pprint({word * 4 for word in ("pear", "fig", "apple")}, width=20)
    pprint.pprint(frozenset(word * 4 for word in ("pear", "fig", "apple")), width=30)
    nothing: set[int] = set()
    pprint.pprint(nothing, width=2)
    mixed: list[int | str | list[int]] = [1, "two", [3, 4, 5]]
    pprint.pprint(mixed, width=10)
    holes: dict[str, int | None] = {"b": None, "a": 1}
    pprint.pprint(holes, width=8)


def containers() -> None:
    pprint.pprint(deque([1, 2, 3]))
    pprint.pprint(deque(["alpha", "beta", "gamma"], maxlen=5), width=20)
    pprint.pprint(deque(["alpha", "beta", "gamma"]), width=20)
    pprint.pprint(Counter("abracadabra"), width=20)
    rows: defaultdict[str, list[int]] = defaultdict(list)
    rows["even"].append(2)
    rows["also"].append(4)
    pprint.pprint(rows)
    pprint.pprint(rows, width=30)
    pprint.pprint(OrderedDict([("b", "x" * 12), ("a", "y" * 12)]), width=30)
    pprint.pprint(ChainMap({"b": 1, "a": 2}, {"c": 3}), width=20)


def documents(data: dict[str, Any]) -> None:
    pprint.pprint(data, width=30)
    pprint.pprint(data)


def printers() -> None:
    printer = pprint.PrettyPrinter(indent=2, width=20, compact=True, sort_dicts=False)
    printer.pprint({"b": [1, 2, 3, 4, 5, 6, 7, 8], "a": [9]})
    print(printer.pformat(["x" * 9, "y" * 9]))
    print(printer.isreadable(["1", "<a>"]), printer.isreadable([Plain(1)]), printer.isrecursive([1]))
    print(pprint.isreadable({"a": [1.5, 2.0]}), pprint.isreadable(Color.RED), pprint.isrecursive([1]))
    print(pprint.saferepr({"b": [1, 2], "a": []}), pprint.saferepr((1, (2,), (3, 4))))
    print(refused(-1, 80, None), refused(1, 0, None), refused(1, 80, 0), refused(0, 1, None), refused(1, -5, 3))


def streams() -> None:
    sink = io.StringIO()
    pprint.pprint({"b": 1, "a": 2}, stream=sink)
    pprint.pprint([1, 2, 3], sink, 1, 4)
    pp({"b": 1, "a": 2}, sink)
    print(repr(sink.getvalue()))
    pprint.pprint([1, 2], stream=sys.stdout)
    pprint.pprint([3], stream=None)


def main() -> None:
    plain_values()
    nested()
    texts()
    objects()
    groups()
    containers()
    documents({"name": "lamp", "sizes": [1, 2.5, None, True], "more": {"z": "last", "a": []}})
    printers()
    streams()


if __name__ == "__main__":
    main()
