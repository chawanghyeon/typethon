from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass
class Node:
    kind: str
    num: int
    items: list[Node]


def parse(toks: list[int], pos: inout[list[int]]) -> Node:
    t = toks[pos[0]]
    pos[0] += 1
    if t >= 0:
        empty: list[Node] = []
        return Node("num", t, empty)
    kids: list[Node] = []
    while toks[pos[0]] != -2:
        kids.append(parse(toks, pos))
    pos[0] += 1
    return Node("list", 0, kids)


def total(n: Node) -> int:
    s = n.num
    for k in n.items:
        s += total(k)
    return s


def main() -> None:
    toks = [-1, 1, -1, 2, 3, -2, 4, -2]
    pos = [0]
    tree = parse(toks, pos)
    print(total(tree), len(tree.items))


if __name__ == "__main__":
    main()
