from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass(frozen=True)
class Point:
    x: int
    y: int

    def far(self) -> int:
        return abs(self.x) + abs(self.y)


class Visited(Point):
    def __init__(self, x: int, y: int) -> None:
        super().__init__(x, y)
        self.times: int = 0
        self.names: list[str] = []

    def visit(self: inout[Visited], name: str) -> None:
        self.times += 1
        self.names.append(name)


def main() -> None:
    spot = Visited(2, -3)
    spot.visit("a")
    spot.visit("b")
    spot.times += 10
    print(spot.times, spot.names, spot.far())
    print(spot, spot == Visited(2, -3))


if __name__ == "__main__":
    main()
