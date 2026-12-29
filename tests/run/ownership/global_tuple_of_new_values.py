from __future__ import annotations

from collections import Counter
from typing import Self

from typethon import inout

BUSY: Counter[str] = Counter()
TOP: dict[int, str] = {}
N: int | None = 3


def reset() -> None:
    global BUSY, TOP, N
    BUSY, TOP, N = Counter(), {}, None
    BUSY["a"] += 1


def rows(xs: list[int]) -> list[tuple[int, str | None]]:
    a: Counter[int] = Counter()
    b: list[int] = []
    a, b = Counter(), []
    b.append(sum(a.values()))
    return [(b[0], None)] + [(x, "z") for x in xs]


class Box:
    def __init__(self) -> None:
        self.a: Counter[str] = Counter()
        self.b: str | None = "x"

    def clear(self: inout[Self]) -> None:
        self.a, self.b = Counter(), None


def main() -> None:
    reset()
    print(BUSY, TOP, N, rows([1]))
    box = Box()
    box.clear()
    print(box.a, box.b)


if __name__ == "__main__":
    main()
