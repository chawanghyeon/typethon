from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import date

    Names = list[str]


class Mode(Enum):
    fast = 3
    slow = 1


version: str
version = "1.2"
quick = Mode["fast"]
first = second = 4


def loaded(text: str) -> int:
    import json

    found: dict[str, int] = json.loads(text)
    return found["n"]


def rooted(n: int, exact: bool) -> str:
    if exact:
        from math import sqrt as root

        return f"{root(n):.3f}"
    else:
        from math import isqrt as root

        return str(root(n))


class Clock:
    def __init__(self, year: int) -> None:
        from datetime import date as day

        self.start: date = day(year, 1, 2)

    def shown(self, names: Names) -> str:
        import os.path

        def joined() -> str:
            from functools import reduce

            return reduce(lambda a, b: a + "/" + b, names)

        return os.path.join(joined(), self.start.isoformat())


def sqrt(n: int) -> int:
    return -n


def json(n: int) -> int:
    return n * 2


def main() -> None:
    print(loaded('{"n": 5}'), rooted(10, True), rooted(10, False))
    print(Clock(2024).shown(["a", "b"]))
    print(sqrt(3), json(4), version, quick.name, quick.value, first + second)


if __name__ == "__main__":
    main()
