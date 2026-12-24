from __future__ import annotations, division

import os, turtle  # noqa: E401
from typing import Any, Callable, Iterable


def total(g: Callable[[int], int], xs: Iterable[int]) -> Any:
    return sum(g(x) for x in xs)


def main() -> None:
    print(total(lambda x: x, [1]), os.sep)


if __name__ == "__main__":
    main()
