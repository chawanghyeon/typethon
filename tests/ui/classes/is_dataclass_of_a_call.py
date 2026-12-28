from dataclasses import dataclass, is_dataclass


class Shape:
    def area(self) -> int:
        return 0


@dataclass
class Square(Shape):
    side: int


@dataclass
class Strip(Shape):
    length: int


def made(n: int) -> Shape:
    return Square(n) if n > 0 else Shape()


def main() -> None:
    print(is_dataclass(made(1)), Strip(2).length)


if __name__ == "__main__":
    main()
