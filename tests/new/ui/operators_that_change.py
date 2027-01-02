from typing import Self

from typethon import borrow, inout


class Box:
    def __init__(self) -> None:
        self.n: int = 0

    def __getitem__(self: inout[Self], key: int) -> int:
        self.n += key
        return self.n

    def __len__(self: inout[Self]) -> int:
        self.n += 1
        return self.n

    def __contains__(self: inout[Self], key: int) -> bool:
        self.n += 1
        return True

    def __add__(self: inout[Self], key: int) -> int:
        self.n += 1
        return 1


def f(b: Box) -> int:
    return b[1]


def g(b: Box) -> int:
    return len(b)


def h(b: Box) -> bool:
    return 1 in b


def i(b: Box) -> int:
    return b + 1


def main() -> None:
    b = Box()
    print(f(b), g(b), h(b), i(b), b.n)


if __name__ == "__main__":
    main()
