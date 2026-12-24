from dataclasses import dataclass

LINE = "{0.x}"


@dataclass
class Point:
    x: int


def main() -> None:
    print(LINE.format(Point(1)))


if __name__ == "__main__":
    main()
