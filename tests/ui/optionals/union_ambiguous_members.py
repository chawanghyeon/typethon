from dataclasses import dataclass


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    r: int


def flag(x: int | bool) -> None:
    print(x)


def number(x: int | float) -> None:
    print(x)


def shape(x: Shape | Circle) -> None:
    print(x)


def twice(x: str | str) -> None:
    print(x)


def main() -> None:
    flag(1)
    number(1)
    shape(Circle("c", 1))
    twice("a")


if __name__ == "__main__":
    main()
