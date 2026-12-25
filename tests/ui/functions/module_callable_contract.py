from collections.abc import Callable

from typethon import inout


def call(f: Callable[[inout[list[int]]], None], xs: inout[list[int]]) -> None:
    f(xs)
