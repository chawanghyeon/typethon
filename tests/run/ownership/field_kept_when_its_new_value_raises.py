from __future__ import annotations

from dataclasses import dataclass, field

from typethon import inout


@dataclass
class Node:
    name: str
    after: Node | None = None
    tags: list[str] = field(default_factory=list)


def made(name: str, fail: bool) -> Node:
    if fail:
        raise ValueError(name)
    return Node(name)


def put(v: inout[Node], fail: bool) -> str:
    rest: Node | None = Node("start")
    try:
        rest, v.after = v.after, made("new", fail)
    except ValueError as e:
        return f"{e} {rest} {v}"
    return f"{rest} {v}"


def swap(v: inout[Node], fail: bool) -> str:
    old: list[str] = ["old"]
    try:
        old, v.tags = v.tags, [made(n, fail).name for n in "ab"]
    except ValueError as e:
        print("failed", e, old, v.tags)
    return f"{old} {v.tags}"


def main() -> None:
    for fail in (True, False):
        v = Node("v", Node("w", None, ["t"]), ["x"])
        print(put(v, fail))
        print(swap(v, fail))
        print(v)


if __name__ == "__main__":
    main()
