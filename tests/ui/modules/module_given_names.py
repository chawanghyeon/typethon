from collections.abc import Callable
from typing import Annotated

SEEN: list[str] = []


def _positive(n: int) -> bool:
    return n > 0


def scaled(n: Annotated[int, _positive]) -> int:
    return n * 2


def named(n: Annotated[int, SEEN]) -> int:
    global SEEN
    SEEN.append(str(n))
    return len(SEEN)


def table() -> dict[str, Callable[[int], int]]:
    return {"scaled": scaled, "named": named}
