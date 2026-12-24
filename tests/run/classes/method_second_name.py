from typing import Self

from typethon import inout


class Pack:
    def __init__(self) -> None:
        self.parts: list[str] = []

    WIDTH = 2

    def add(self: inout[Self], n: int, width: int = WIDTH) -> None:
        self.parts.append(str(n).zfill(width))

    put = add

    def __str__(self) -> str:
        return ",".join(self.parts)

    __repr__ = __str__

    def size(self) -> int:
        return len(self.parts)

    __len__ = size


class Loud(Pack):
    def size(self) -> int:
        return 100

    def add(self: inout[Self], n: int, width: int = 0) -> None:
        self.parts.append(f"{n}!")


def main() -> None:
    for p in [Pack(), Loud()]:
        p.add(1)
        p.put(2)
        print(p, repr(p), len(p), p.size())


if __name__ == "__main__":
    main()
