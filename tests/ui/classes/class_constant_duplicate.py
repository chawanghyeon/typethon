from dataclasses import dataclass


@dataclass
class Point:
    x: int
    LIMIT = 3
    LIMIT = 4


@dataclass
class Line:
    x: int
    REPEAT = 1

    def REPEAT(self) -> int:
        return 1


def main() -> None:
    print(Point(1).x, Line(1).x)


if __name__ == "__main__":
    main()
