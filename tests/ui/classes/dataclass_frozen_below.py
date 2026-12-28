from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    x: int


class Visited(Point):
    def __init__(self, x: int) -> None:
        super().__init__(x)
        self.times: int = 0


def main() -> None:
    spot = Visited(2)
    spot.times += 1
    spot.x = 3
    print(spot.times, spot.x)


if __name__ == "__main__":
    main()
