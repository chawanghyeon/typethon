from typing import Annotated

from tinypkg import Mark, hint

TWICE = Mark("first")
TWICE = Mark("second")
SIZES: list[int] = []

if SIZES:
    BRANCH = Mark("a")
else:
    BRANCH = Mark("b")


def one(n: Annotated[int, TWICE]) -> int:
    return n


def two(n: Annotated[int, BRANCH]) -> int:
    return n


def shown() -> None:
    print(hint(one, "n"), hint(two, "n"))
