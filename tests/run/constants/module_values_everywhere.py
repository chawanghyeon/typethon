from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum
from typing import NewType

UserId = NewType("UserId", int)
LETTERS = frozenset(chr(c) for c in range(97, 100))
SIZE = len(frozenset({1, 2}))
BIG = 2**10
ROOT = math.sqrt(BIG)
ADMIN = UserId(1)
WORDS: list[str] = ["to", "be", "or", "not", "to", "be"]
COUNTS = {w: WORDS.count(w) for w in WORDS}
PAIRS = [(w, n) for w, n in COUNTS.items() if n > 1]
EMPTY: list[int] = []
LABEL = f"{BIG}:{len(WORDS)}"
MAYBE: int | None = COUNTS.get("nope")


class Color(Enum):
    RED = 1
    BLUE = 2


NAMES = {Color.RED: "rouge", Color.BLUE: "bleu"}


@dataclass
class Item:
    name: str
    tags: list[str] = field(default_factory=list)
    limit: int = SIZE

    def __str__(self) -> str:
        return f"{self.name}/{len(WORDS)}"


class Special(Item):
    def total(self) -> int:
        return self.limit + BIG


ITEMS = {"a": Item("a"), "b": Item("b", ["x"])}
SHOWN = str(Item("z"))
SPECIAL = Special("s", [], 5)


def each() -> Iterator[str]:
    for w in WORDS:
        yield w.upper()


def longest(words: list[str] = WORDS, least: int = BIG) -> int:
    return max([len(w) for w in words]) + least


def lookup(name: str) -> str:
    item = ITEMS.get(name)
    if item is None:
        return "none"
    return f"{item} {item.tags} {NAMES[Color.RED]}"


def shadow(WORDS: int) -> int:
    ITEMS = WORDS + 1
    return ITEMS


def main() -> None:
    print(sorted(LETTERS), SIZE, BIG, ROOT, ADMIN, LABEL, MAYBE, EMPTY)
    print(COUNTS, PAIRS, NAMES[Color.BLUE], SHOWN, SPECIAL.total(), SPECIAL)
    print(list(each())[:2], longest(), longest(["abc"]), longest(least=1), shadow(3))
    print(lookup("a"), lookup("b"), lookup("c"), "to" in WORDS, len(ITEMS))
    first = WORDS[0]
    copied = WORDS.copy()
    copied.append(first)
    print(copied, [w for w in WORDS if w in LETTERS or len(w) == 2], sum(n for _, n in PAIRS))
    twice = [n * BIG for n in COUNTS.values()]
    print(twice, list(map(lambda w: w + LABEL, WORDS))[:1])
    if MAYBE is not None:
        print(MAYBE + 1)
    for key, item in ITEMS.items():
        print(key, item, item.limit)


if __name__ == "__main__":
    main()
