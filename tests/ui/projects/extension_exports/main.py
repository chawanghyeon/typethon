import re

from util import clean, wait


class Held:
    def __init__(self) -> None:
        self.p: re.Pattern = re.compile("a")

    async def two(self) -> int:
        return 1


def total(xs: list[int], /) -> int:
    rows = [[1]]
    clean(rows)
    return sum(xs) + len(rows)


def table(n: re.Pattern) -> int:
    return n.groups


async def three() -> int:
    return await wait(3)
