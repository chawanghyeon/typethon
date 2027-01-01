from collections.abc import Iterator
from typing import Self

from typethon import inout


class Base:
    def __init__(self) -> None:
        self.names: list[list[int]] = [[1], [2]]

    def taken(self: inout[Self]) -> Iterator[int]:
        while self.names:
            yield len(self.names.pop())


def main() -> None:
    held: list[Base] = [Base(), Base()]
    for b in held:
        first = b.names[0]
        for name in b.taken():
            print(name)
        print(first)
    for b in held:
        b.names.append([3])
        for name in b.taken():
            print(name, b.names)
    for b in held:
        b.names.append([3])
        for row in b.names:
            for name in b.taken():
                print(name)
            print(row)


if __name__ == "__main__":
    main()
