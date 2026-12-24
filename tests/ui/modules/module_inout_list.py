from typethon import inout


def grow(rows: inout[list[list[int]]]) -> None:
    rows.append([1])
