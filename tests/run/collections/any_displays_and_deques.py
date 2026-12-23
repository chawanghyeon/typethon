import json
from collections import Counter, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from itertools import chain, islice
from typing import Any

from typethon import own


@dataclass
class Entry:
    kind: str
    items: deque[bytes] = field(default_factory=deque)


def total(sizes: Iterable[int]) -> int:
    return sum(sizes)


def twice(n: int) -> int:
    return double(n)


COMMANDS: dict[str, Callable[[int], int]] = {"twice": twice}


def double(n: int) -> int:
    return n * FACTOR


FACTOR = 2
WORDS: list[str] = ["a"]


def dump(key: str, extra: own[Any], parts: list[str]) -> str:
    return json.dumps([key, extra, len(parts), *parts])


def main() -> None:
    entry = Entry("list")
    for word in (b"a", b"b", b"c", b"d"):
        entry.items.append(word)
    print(list(islice(entry.items, 1, 3)))
    print(list(chain(entry.items, [b"z"])))
    sizes: deque[int] = deque([1, 2, 3])
    counted: Counter[int] = Counter([4, 4, 5])
    print(total(sizes), total(counted))
    print(dump("k", {"n": 1}, ["x", "y"]))
    fields: dict[str, int] = {"b": 2}
    given: Any = "v"
    print(json.dumps({"a": given, **fields}))
    print(COMMANDS["twice"](4), WORDS)


if __name__ == "__main__":
    main()
