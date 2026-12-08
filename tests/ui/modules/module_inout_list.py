from typethon import inout


def grow(xs: inout[list[int]]) -> None:
    xs.append(1)
