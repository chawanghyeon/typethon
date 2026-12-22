from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Node:
    name: str
    kids: list[Node]


@dataclass
class Dir:
    name: str
    subs: list[Dir]

    def paths(self, prefix: str) -> Iterator[str]:
        here = prefix + "/" + self.name
        yield here
        for sub in self.subs:
            yield from sub.paths(here)


def leaf(name: str) -> Node:
    return Node(name, [])


def chain(n: int) -> Node:
    if n == 0:
        return leaf("end")
    return Node(f"n{n}", [chain(n - 1)])


def walk(node: Node) -> Iterator[str]:
    yield node.name
    for kid in node.kids:
        yield from walk(kid)


def ping(n: int) -> Iterator[int]:
    if n > 0:
        yield n
        yield from pong(n - 1)


def pong(n: int) -> Iterator[int]:
    if n > 0:
        yield -n
        for x in ping(n - 1):
            yield x * 2


def combos(letters: str, i: int, prefix: str) -> Iterator[str]:
    if i == len(letters):
        yield prefix
        return
    yield from combos(letters, i + 1, prefix)
    yield from combos(letters, i + 1, prefix + letters[i])


def checked(n: int) -> Iterator[int]:
    if n == 0:
        raise ValueError("bottom")
    yield n
    yield from checked(n - 1)


def main() -> None:
    tree = Node("root", [leaf("a"), Node("b", [leaf("c"), leaf("d")]), leaf("e")])
    print(list(walk(tree)))
    print(list(ping(5)), list(pong(4)))
    print(sorted(combos("abc", 0, "")))
    for s in combos("abc", 0, ""):
        if s == "ab":
            break
        print(s)
    it = walk(tree)
    print(next(it), next(it))
    print(next(it), next(it, "none"))
    try:
        for v in checked(3):
            print(v)
    except ValueError as e:
        print("caught", e)
    root = Dir("usr", [Dir("bin", []), Dir("lib", [Dir("python", [])])])
    for path in root.paths(""):
        print(path)
    big = chain(400)
    count = 0
    last = ""
    for name in walk(big):
        count += 1
        last = name
    print(count, last)
    deeper = walk(big)
    print(next(deeper))
    print(next(deeper))
    unused = combos("xyz", 0, "")  # noqa: F841


if __name__ == "__main__":
    main()
