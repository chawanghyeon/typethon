from contextlib import closing
from typing import Self

from typethon import inout


class Res:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def close(self: inout[Self]) -> None:
        print("close", self.name)


def named() -> None:
    r = Res("a")
    with closing(r):
        r = Res("b")
        print(r.name)


def bound() -> None:
    with closing(Res("c")) as kept:
        kept = Res("d")
        print(kept.name)


def nested() -> None:
    with closing(Res("e")) as one:
        with closing(Res("f")) as one:
            print(one.name)


def main() -> None:
    named()
    bound()
    nested()


if __name__ == "__main__":
    main()
