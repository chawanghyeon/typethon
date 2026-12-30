from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Leaf:
    n: int


@dataclass
class Fork:
    parts: list[int]


@dataclass
class Box:
    held: Leaf | Fork | None = None
    more: list[Leaf] | None = None


def main() -> None:
    b = Box(Leaf(3), [Leaf(1)])
    for _ in range(2):
        if isinstance(b.held, Leaf):
            old, b.held = b.held, Fork([1])
            print(old.n)
        elif b.held is not None:
            other, b.held = b.held, None
            other.parts.append(4)
            print(other)
    if b.more is not None:
        xs, b.more = b.more, None
        xs.append(Leaf(2))
        print(xs, b)
        ys, b.more = b.more, [Leaf(9)]
        print(ys, b)


if __name__ == "__main__":
    main()
