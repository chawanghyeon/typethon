from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    x: int


@dataclass
class Moving(Point):
    speed: int = 0


@dataclass
class Plain:
    x: int


@dataclass(frozen=True)
class Fixed(Plain):
    y: int = 0


def main() -> None:
    print(Moving(1), Fixed(1))


if __name__ == "__main__":
    main()
