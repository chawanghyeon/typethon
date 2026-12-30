from collections.abc import Iterator
from typing import Self

from typethon import inout


class Base:
    def __init__(self) -> None:
        self.names: list[str] = ["a", "b"]

    def each(self, by: int = 1) -> Iterator[str]:
        for name in self.names:
            yield name * by

    def taken(self: inout[Self]) -> Iterator[str]:
        while self.names:
            yield self.names.pop()


class Sub(Base):
    def each(self, by: int = 1) -> Iterator[str]:
        yield f"sub{by}"

    def taken(self: inout[Self]) -> Iterator[str]:
        self.names.append("z")
        yield "z"


def main() -> None:
    held: list[Base] = [Base(), Sub()]
    for b in held:
        for name in b.each(2):
            print(name)
        for name in b.each():
            print(name)
        for name in b.each(by=3):
            print(name)
        for name in b.taken():
            print(name)


if __name__ == "__main__":
    main()
