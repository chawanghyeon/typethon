from __future__ import annotations

from dataclasses import dataclass, field

from typethon import own


@dataclass
class Leaf:
    tags: list[str]


@dataclass
class Node:
    name: str
    after: Node | None = None
    leaf: Leaf | None = None
    tags: list[str] = field(default_factory=list)


def grown(v: own[Node | None], fail: bool) -> Node | None:
    if v is None:
        return None
    rest, v.after = v.after, None
    v.after = Node(v.name + "!", rest)
    if fail:
        raise ValueError(v.name)
    return v.after


def tags(v: own[Node | None]) -> list[str]:
    if v is not None and v.after is not None and v.after.leaf is not None:
        return v.after.leaf.tags
    return []


def leaves(names: list[str]) -> list[Leaf]:
    out: list[Leaf] = []
    for name in names:
        node = Node(name, Node("in", None, Leaf([name]))) if name else None
        if node is None or node.after is None or node.after.leaf is None:
            continue
        out.append(node.after.leaf)
    return out


def main() -> None:
    print(grown(None, False), grown(Node("a"), False), grown(Node("a", Node("b")), False))
    try:
        print(grown(Node("c", Node("d")), True))
    except ValueError as e:
        print("failed", e)
    print(
        tags(None), tags(Node("a", Node("b"))), tags(Node("a", Node("b", Node("c"), Leaf(["x", "y"]), ["z"]), Leaf([])))
    )
    print(leaves(["p", "", "q"]))


if __name__ == "__main__":
    main()
