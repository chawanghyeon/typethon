from typing import Self

from typethon import inout


class Box:
    def __init__(self) -> None:
        self.v: int = 0
        self.size = 3

    @property
    def size(self) -> int:
        return self.v

    @size.setter
    def size(self: inout[Self], value: int) -> None:
        self.v = value


def main() -> None:
    print(Box().size)


if __name__ == "__main__":
    main()
