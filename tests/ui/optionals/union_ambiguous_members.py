from dataclasses import dataclass


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    r: int


def flag(x: dict[int | bool, str]) -> None:
    print(len(x))


def number(x: set[int | float]) -> None:
    print(len(x))


def shape(x: Shape | Circle) -> None:
    print(x)


def twice(x: str | str) -> None:
    print(x)


def main() -> None:
    flag({1: "a"})
    number({1, 2.5})
    shape(Circle("c", 1))
    twice("a")


if __name__ == "__main__":
    main()
