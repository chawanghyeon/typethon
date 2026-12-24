from collections.abc import Iterator

from typethon import inout


def taken(xs: inout[list[int]]) -> Iterator[int]:
    while xs:
        yield xs.pop()
