from typethon import inout


def clean(rows: inout[list[list[int]]]) -> None:
    rows.append([1])


async def wait(n: int) -> int:
    return n
