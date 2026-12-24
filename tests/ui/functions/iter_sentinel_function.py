from typing import Self

from typethon import inout


class Reader:
    def __init__(self) -> None:
        self.n: int = 0

    def step(self: inout[Self]) -> int:
        self.n += 1
        return self.n


def made() -> None:
    for x in iter(Reader().step, 3):
        print(x)


def rebound() -> None:
    r = Reader()
    for x in iter(r.step, 3):
        print(x)
        r = Reader()


def with_parameter() -> None:
    for x in iter(lambda n: n, 3):
        print(x)


def main() -> None:
    made()
    rebound()
    with_parameter()


if __name__ == "__main__":
    main()
