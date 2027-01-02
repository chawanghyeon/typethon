from contextlib import closing
from typing import Self

from typethon import inout


class Door:
    def __init__(self) -> None:
        self.shut: bool = False

    def close(self: inout[Self]) -> None:
        self.shut = True


def main() -> None:
    door = Door()
    with closing(door):
        print(door.shut)
    print(door.shut)


if __name__ == "__main__":
    main()
