from typethon import inout
from typing import Self
class Base:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Counted:
    def __init__(self) -> None:
        self.count: int = 0

    def bump(self: inout[Self]) -> int:
        self.count += 1
        return self.count


class Both(Base, Counted):
    pass


def main() -> None:
    print(Both("x").bump())


if __name__ == "__main__":
    main()
