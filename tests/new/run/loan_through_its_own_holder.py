from collections.abc import Iterator
from typing import Self

from typethon import inout


class Base:
    def __init__(self) -> None:
        self.names: list[str] = ["a", "b"]

    def taken(self: inout[Self]) -> Iterator[str]:
        while self.names:
            yield self.names.pop()


def main() -> None:
    held: list[Base] = [Base(), Base()]
    for b in held:
        for name in b.taken():
            print(name)


if __name__ == "__main__":
    main()
