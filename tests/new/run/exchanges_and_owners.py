from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass
class Part:
    names: list[str]


@dataclass
class Link:
    item: Part
    after: Link | None = None


@dataclass
class Chain:
    head: Link | None = None


def drain(chain: inout[Chain]) -> list[Part]:
    out: list[Part] = []
    node, chain.head = chain.head, None
    while node is not None:
        after, node.after = node.after, None
        out.append(node.item)
        node = after
    return out


def shout(node: inout[Link]) -> None:
    while node.after is not None:
        node.item.names.append("!")
        node = node.after
    node.item.names.append("?")


def renamed() -> list[int]:
    a = [1]
    b = a
    return b


def turned(rows: inout[list[list[int]]], at: int) -> list[int]:
    cur = [0]
    try:
        cur, rows[at] = rows[at], cur
    except IndexError as e:
        print("caught", e, cur)
    return cur


def main() -> None:
    first = Link(Part(["x"]), Link(Part(["y"])))
    shout(first)
    print(first)
    c = Chain(Link(Part(["a"]), Link(Part(["b"]))))
    print(drain(c), c, renamed())
    rows = [[1], [2, 3]]
    print(turned(rows, 1), turned(rows, 5), rows)
    d = {"a": [1], "b": [2]}
    d["a"], d["b"] = d["b"], d["a"]
    print(d)


if __name__ == "__main__":
    main()
