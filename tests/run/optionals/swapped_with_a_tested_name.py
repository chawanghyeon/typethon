from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass
class Node:
    n: int
    after: Node | None = None


@dataclass
class Rack:
    head: Node | None = None


def turn(r: inout[Rack]) -> None:
    rest: Node | None = Node(5)
    while rest is not None:
        r.head, rest = rest, r.head
        if rest is not None and rest.n == 1:
            break


def main() -> None:
    r = Rack(Node(1))
    turn(r)
    print(r)


if __name__ == "__main__":
    main()
