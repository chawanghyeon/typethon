from collections.abc import Callable

from typethon import inout


def grow(xs: inout[list[int]]) -> None:
    xs.append(1)


def growing() -> Callable[[inout[list[int]]], None]:
    return grow
