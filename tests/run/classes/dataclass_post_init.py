from dataclasses import dataclass, field
from typing import Self

from typethon import inout


@dataclass
class Rect:
    width: int
    height: int
    area: int = 0
    name: str = field(default="rect", kw_only=True)

    def __post_init__(self: inout[Self]) -> None:
        if self.width < 0:
            raise ValueError("negative width")
        self.area = self.width * self.height
        self.name = self.name + "!"


@dataclass
class Square(Rect):
    side: int = field(default=1, kw_only=True)

    def __post_init__(self: inout[Self]) -> None:
        self.area = self.width * self.width


def main() -> None:
    r = Rect(3, 4)
    print(r)
    print(Rect(2, 5, 99, name="big"))
    try:
        Rect(-1, 2)
    except ValueError as e:
        print("caught", e)
    print(Square(3, 3, side=2))
    areas = [Rect(1, 1).area, Rect(2, 2).area]
    print(areas)


if __name__ == "__main__":
    main()
