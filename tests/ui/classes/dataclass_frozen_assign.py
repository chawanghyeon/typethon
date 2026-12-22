from dataclasses import dataclass

from typethon import inout


@dataclass(frozen=True)
class Point:
    x: int
    y: int
    names: list[str]

    def bump(self) -> None:
        self.x += 1


def reset(p: inout[Point]) -> None:
    p.y = 0


def main() -> None:
    p = Point(1, 2, [])
    p.x = 5
    points = [Point(3, 4, []), Point(5, 6, [])]
    for q in points:
        q.y = 9
    p.names.append("a")
    reset(p)
    p.bump()


if __name__ == "__main__":
    main()
