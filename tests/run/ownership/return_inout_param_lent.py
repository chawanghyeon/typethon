from dataclasses import dataclass, field

from typethon import borrow, inout


@dataclass
class Box:
    items: list[int] = field(default_factory=list)


def grown(xs: inout[list[int]], n: int) -> borrow[list[int]]:
    xs.append(n)
    return xs


def filled(box: inout[Box], n: int) -> borrow[Box]:
    box.items.append(n)
    return box


def longer(a: inout[list[int]], b: inout[list[int]]) -> borrow[list[int]]:
    return a if len(a) >= len(b) else b


def main() -> None:
    xs = [1, 2]
    print(len(grown(xs, 3)))
    grown(xs, 4).append(5)
    print(xs)
    box = Box()
    filled(filled(box, 1), 2)
    print(box, filled(box, 3).items[-1])
    ys = [9]
    longer(xs, ys).append(6)
    print(xs, ys)
    kept = grown(ys, 8).copy()
    ys.clear()
    print(kept, ys)


if __name__ == "__main__":
    main()
