from typing import NamedTuple


class Shape(NamedTuple):
    sides: int

    def double(self) -> int:
        return self.sides * 2


class Late(NamedTuple):
    a: int = 0
    b: int


def main() -> None:
    print(Shape(3), Late(1, 2))


if __name__ == "__main__":
    main()
