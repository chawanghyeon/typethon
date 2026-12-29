from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Base:
    score: int = 1

    def same(self) -> Self:
        raise NotImplementedError


@dataclass
class A(Base):
    a: int = 5

    def same(self) -> A:
        return A(self.score + 1)


@dataclass
class B(Base):
    b: str = "x"

    def same(self) -> B:
        return B(self.score + 1)


def put(held: inout[list[A | B]], y: A | B) -> None:
    held.append(y.same())


def main() -> None:
    held: list[A | B] = [A()]
    for x in [A(), B()]:
        print(x.score)
    y: A | B = B() if len(held) else A()
    held.append(y.same())
    print(held)


if __name__ == "__main__":
    main()
