from typing import Self

from typethon import inout


class Box:
    def __init__(self, width: int) -> None:
        self.width: int = width

    def grow(self: inout[Self]) -> None:
        self.last = self.width


def main() -> None:
    print(Box(3).width)


if __name__ == "__main__":
    main()
