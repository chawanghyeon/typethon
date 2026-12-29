import copy
from collections.abc import Generator
from contextlib import contextmanager
from typing import Self

from typethon import inout


class Box:
    def __init__(self) -> None:
        self.items: list[int] = []


@contextmanager
def boxed(n: int) -> Generator[Box]:
    box = Box()
    if n == 0:
        print("none")
    elif n > 5:
        raise ValueError("too many")
    yield box
    print(n, box.items)


class Shelf:
    def __init__(self) -> None:
        self.box: Box = Box()

    def fill(self: inout[Self], n: int) -> list[int]:
        with boxed(n) as box:
            box.items.append(n)
            self.box.items.append(n)
            return box.items.copy()


def kept(n: int) -> Box:
    with boxed(n) as box:
        box.items.append(1)
        return copy.deepcopy(box)


def changed(n: int) -> None:
    with boxed(n):
        other = Box()
        print(len(other.items))


def main() -> None:
    s = Shelf()
    print(s.fill(3), s.box.items)
    try:
        s.fill(7)
    except ValueError as e:
        print(e)
    print(kept(1).items)
    changed(1)
    for i in range(2):
        with boxed(i) as box:
            box.items.append(i)
    print([len(b.items) for b in [s.box]])


if __name__ == "__main__":
    main()
