from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from random import Random
from typing import Self

from typethon import inout, own

Key = tuple[int, str]


@dataclass
class Node:
    key: Key
    weight: int
    size: int = 1
    left: Node | None = None
    right: Node | None = None

    def resize(self: inout[Self]) -> None:
        self.size = 1 + size_of(self.left) + size_of(self.right)


def size_of(node: Node | None) -> int:
    return 0 if node is None else node.size


def split(node: own[Node | None], key: Key) -> tuple[Node | None, Node | None]:
    if node is None:
        return None, None
    if node.key < key:
        inner, node.right = node.right, None
        low, high = split(inner, key)
        node.right = low
        node.resize()
        return node, high
    inner, node.left = node.left, None
    low, high = split(inner, key)
    node.left = high
    node.resize()
    return low, node


def merge(low: own[Node | None], high: own[Node | None]) -> Node | None:
    if low is None or high is None:
        return high if low is None else low
    if low.weight > high.weight:
        inner, low.right = low.right, None
        low.right = merge(inner, high)
        low.resize()
        return low
    inner, high.left = high.left, None
    high.left = merge(low, inner)
    high.resize()
    return high


def walk(node: Node | None) -> Iterator[Key]:
    if node is not None:
        yield from walk(node.left)
        yield node.key
        yield from walk(node.right)


@dataclass
class Ranks:
    rng: Random = field(default_factory=lambda: Random(8), repr=False, compare=False)
    root: Node | None = None
    scores: dict[str, int] = field(default_factory=dict)

    def __len__(self) -> int:
        return size_of(self.root)

    def __getitem__(self, place: int) -> Key:
        if not -len(self) <= place < len(self):
            raise IndexError(f"no place {place}")
        node = self.root
        skip = place % len(self)
        while node is not None:
            before = size_of(node.left)
            if skip == before:
                return node.key
            if skip < before:
                node = node.left
            else:
                skip -= before + 1
                node = node.right
        raise AssertionError("sizes are wrong")

    def put(self: inout[Self], name: str, score: int) -> int:
        old = self.scores.get(name)
        if old is not None:
            root, self.root = self.root, None
            low, rest = split(root, (-old, name))
            _, high = split(rest, (-old, name + "\0"))
            self.root = merge(low, high)
        self.scores[name] = score
        root, self.root = self.root, None
        low, high = split(root, (-score, name))
        place = size_of(low)
        self.root = merge(merge(low, Node((-score, name), self.rng.getrandbits(30))), high)
        return place + 1


def main() -> None:
    ranks = Ranks()
    for i, name in enumerate(["ann", "bö", "cy", "dee", "eve", "fay", "gus"] + [f"p{n:02d}" for n in range(60)]):
        ranks.put(name, i * 37 % 50)
    print(len(ranks), [ranks[i] for i in (0, 1, 30, -2, -1)])
    print([ranks.put("ann", score) for score in (49, 25, -1, 25)], ranks[31])
    keys = list(walk(ranks.root))
    print(keys == sorted(keys), keys == [ranks[i] for i in range(len(ranks))], keys[::9])
    try:
        print(ranks[-68])
    except IndexError as e:
        print(e)


if __name__ == "__main__":
    main()
