from __future__ import annotations

from dataclasses import dataclass, field
from typing import Self

from typethon import inout


@dataclass
class Block:
    name: str
    rows: list[str] = field(default_factory=list)
    under: Block | None = None


def made(name: str) -> Block:
    print("made", name)
    if not name:
        raise ValueError("no name")
    return Block(name)


def rows(n: int) -> list[str]:
    print("rows", n)
    return ["r"] * n


@dataclass
class Page:
    block: Block
    spare: Block | None = None

    def turn(self: inout[Self], name: str) -> Block:
        old, self.block = self.block, made(name)
        old.rows, self.block.rows = self.block.rows, old.rows
        return old

    def flush(self: inout[Self]) -> list[str]:
        out, self.block.rows = self.block.rows, rows(2)
        return out

    def put(self: inout[Self], name: str) -> Block | None:
        old, self.spare = self.spare, Block(name, rows(1))
        return old


def main() -> None:
    p = Page(Block("a", ["x"]))
    print(p.turn("b"), p)
    print(p.flush(), p)
    print(p.put("s"), p.put("t"), p)
    try:
        p.turn("")
    except ValueError as e:
        print(e, p)
    v = Block("v", [], Block("w"))
    rest, v.under = v.under, Block("bc", [], Block("in", ["x"]))
    print(rest, v)


if __name__ == "__main__":
    main()
