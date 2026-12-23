from dataclasses import dataclass, replace

from typethon import borrow


@dataclass
class Point:
    x: int
    y: int
    z: int = 0


class Board:
    def __init__(self) -> None:
        self.held: Point = Point(1, 2, 3)

    @property
    def point(self) -> borrow[Point]:
        print("point")
        return self.held


def shown(name: str, n: int) -> int:
    print(name)
    return n


def main() -> None:
    board = Board()
    print(replace(board.point, z=shown("z", 5)))
    p = Point(1, 2)
    print(replace(p, y=shown("y", 7), x=shown("x", 8)))


if __name__ == "__main__":
    main()
