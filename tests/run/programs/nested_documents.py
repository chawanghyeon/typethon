from __future__ import annotations

import asyncio
import copy
import json
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from typing import Literal

from pydantic import BaseModel

from typethon import borrow, inout, own


@dataclass
class Text:
    body: str


@dataclass
class Group:
    items: list[Text | Group]
    first: Text | Group | None = None
    pair: tuple[int, Text | Group] = field(default_factory=lambda: (0, Text("")))


class Leaf(BaseModel):
    kind: Literal["leaf"]
    n: int


class Not(BaseModel):
    kind: Literal["not"]
    of: Leaf | Not


def walk(node: Text | Group) -> Iterator[str]:
    if isinstance(node, Text):
        yield node.body
        return
    if node.first is not None:
        yield from walk(node.first)
    for item in node.items:
        yield from walk(item)


def shout(node: inout[Text | Group]) -> None:
    if isinstance(node, Text):
        node.body = node.body.upper()
        return
    if node.first is not None:
        shout(node.first)
    for item in node.items:
        shout(item)


async def longest(node: Text | Group) -> int:
    await asyncio.sleep(0)
    if isinstance(node, Text):
        return len(node.body)
    best = 0 if node.first is None else await longest(node.first)
    for item in node.items:
        best = max(best, await longest(item))
    return best


def first_of(node: Group) -> borrow[Text | Group]:
    return node.pair[1]


def unwrapped(node: own[Text | Group]) -> Text:
    if isinstance(node, Text):
        return node
    return Text("group")


async def main_loop(g: Group) -> None:
    print(await longest(g))


def main() -> None:
    g = Group([Text("a"), Group([Text("bcd")], Text("x"))], Group([], Text("y")), (3, Group([Text("in")])))
    print(list(walk(g)))
    whole: Text | Group = copy.deepcopy(g)
    shout(whole)
    print(whole)
    print(g)
    print(first_of(g))
    g.first = Text("new")
    g.pair = (4, Text("other"))
    print(g.first, g.pair)
    asyncio.run(main_loop(g))
    print(unwrapped(Text("t")), unwrapped(g))
    n = Not.model_validate_json('{"kind": "not", "of": {"kind": "not", "of": {"kind": "leaf", "n": 3}}}')
    print(n, n.model_dump_json())
    print(json.dumps(asdict(Group([Text("q")], Text("w")))))


if __name__ == "__main__":
    main()
