from collections.abc import Sequence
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


def main() -> None:
    pass


if __name__ == "__main__":
    main()
