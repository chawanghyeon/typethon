from __future__ import annotations

from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Wagon:
    number: int
    behind: Wagon | None = None
    note: str | None = None


def one(at: inout[Wagon]) -> int:
    if at.behind is not None:
        found, at.behind = at.behind, None
        return found.number
    return 0


def two(at: inout[Wagon]) -> int:
    if at.note is not None:
        found, at.note = at.note, None
        return len(found)
    return 0


def three(at: inout[Wagon]) -> bool:
    known, at.note = at.note, None
    return known is not None


def lift(node: own[Wagon]) -> Wagon:
    return node


def four(node: own[Wagon]) -> Wagon:
    if node.number > 0 and node.behind is not None:
        if node.behind.number > 3:
            child, node.behind = node.behind, None
            node.behind = lift(child)
        return lift(node)
    return node


def main() -> None:
    w = Wagon(1, Wagon(2, Wagon(3)), "ab")
    print(three(w), three(w), one(w), two(w), w, four(Wagon(1, Wagon(4))))


if __name__ == "__main__":
    main()
