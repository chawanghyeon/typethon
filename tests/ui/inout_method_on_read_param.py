from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class C:
    n: int

    def bump(self: inout[Self]) -> None:
        self.n += 1


def poke(c: C) -> None:
    c.bump()


def main() -> None:
    pass


if __name__ == "__main__":
    main()
