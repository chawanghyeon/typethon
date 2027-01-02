from collections.abc import Callable

from typethon import borrow


class Shape:
    def parts(self) -> borrow[list[str]]:
        raise ValueError


class Named(Shape):
    def __init__(self) -> None:
        self.names: list[str] = ["a", "b"]

    def parts(self) -> borrow[list[str]]:
        return self.names

SHAPE: Shape = Named()
TABLE: dict[str, list[list[int]]] = {"a": [[1, 2]]}


def parts_of() -> borrow[list[str]]:
    return SHAPE.parts()


def reset() -> None:
    global SHAPE
    SHAPE = Named()


def row() -> borrow[list[int]]:
    return TABLE["a"][0]


def clear() -> None:
    global TABLE
    TABLE["a"] = []


def main() -> None:
    held = parts_of()
    reset()
    print(held)
    kept = row()
    clear()
    print(kept)


if __name__ == "__main__":
    main()
