from collections.abc import Sequence
from dataclasses import dataclass
from typethon import inout
from typing import TypeVar

T = TypeVar("T")


def made() -> T:
    return made()


def local(n: int) -> None:
    kept: list[T] = []
    print(n, kept)


def given(xs: inout[Sequence[int]]) -> None:
    pass


def returned(xs: list[int]) -> Sequence[int]:
    return xs


@dataclass
class Box:
    size: int

    def put(self, x: T) -> None:
        pass


def main() -> None:
    pass


if __name__ == "__main__":
    main()
