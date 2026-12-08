from dataclasses import dataclass


@dataclass
class Point:
    x: int


class Point2(Point):
    y: int


def main() -> None:
    print(Point2(1))


if __name__ == "__main__":
    main()
