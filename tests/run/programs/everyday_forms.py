import sys
from collections import Counter, OrderedDict, deque
from dataclasses import dataclass


class ParseError(LookupError):
    pass


class Deep(ParseError):
    def __init__(self, line: int) -> None:
        self.line: int = line
        super().__init__(f"line {line}")


@dataclass
class Item:
    name: str
    size: int


def loud(x: int) -> int:
    print("see", x)
    return x


def first(xs: list[int]) -> int:
    return next(x for x in xs if loud(x) > 2)


def kind(err: Exception) -> str:
    if isinstance(err, (KeyError, IndexError)):
        return "missing"
    return "lookup" if isinstance(err, LookupError) else "other"


def main() -> None:
    xs = [1, 2, 3, 4]
    print(next((x for x in xs if x > 2), None))
    print(next((x for x in xs if x > 9), -1))
    print(next((x for x in xs if x > 9), None))
    print(first(xs))
    try:
        print(first([1]))
    except StopIteration as err:
        print("stopped", repr(err))
    print(next(a + b for a in "xyz" for b in "pq" if a != "x"))
    items = [Item("a", 1), Item("b", 2)]
    print(next((i.name for i in items if i.size > 1), "none"))
    table = {"k": 1, "l": 2}
    print(next(iter(table)), next(iter(xs), 0), next(iter(table.items())), next(iter({7: 1}.values()), None))
    print(Counter(c for c in "hello"), deque(x * 2 for x in xs), OrderedDict((w, len(w)) for w in ["a", "bb"]))
    words = {"a": "x", "e": ""}
    v = words.get("a") or words.get("b")
    print(bool(v), bool(words.get("b")), bool(words.get("e")))
    print("%d %5d %i|%-4d|" % (3.9, -2.5, 7, 1e3))  # noqa: UP031
    for err in (KeyError("a"), LookupError("b"), ValueError("c")):
        print(kind(err))
    try:
        raise Deep(3)
    except Deep as deep:
        print(isinstance(deep, LookupError), isinstance(deep, ValueError), isinstance(deep, ParseError))
    try:
        raise ImportError("no module")
    except ImportError as missing:
        print(type(missing).__name__, missing)
    print(sys.byteorder)


if __name__ == "__main__":
    main()
