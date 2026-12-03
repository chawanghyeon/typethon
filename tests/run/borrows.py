from __future__ import annotations

from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Box:
    items: list[int]
    name: str


def take(xs: own[list[int]]) -> None:
    print(len(xs))


def grow(xs: inout[list[int]]) -> None:
    xs.append(1)


def both(xs: inout[list[int]], ys: list[int]) -> None:
    xs.append(len(ys))


def look(xs: list[int]) -> int:
    return len(xs)


def main() -> None:
    xs = [1]
    ys = xs.copy()
    both(xs, [look(xs)])
    xs.append(len(xs))
    take(xs)
    xs = [2]
    grow(xs)
    for y in ys:
        print(y)
    ys.append(look(ys))
    while len(xs) < 5:
        zs = [3]
        take(zs)
        grow(xs)
    b = Box(xs, "box")
    print(b.items[0], b.name, ys)


if __name__ == "__main__":
    main()
