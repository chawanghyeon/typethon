import functools
import json
from collections.abc import Callable
from functools import partial, reduce
from typing import Self

from typethon import inout


def add(a: int, b: int, c: int = 3) -> int:
    return a + 10 * b + 100 * c


def call(f: Callable[[], str], n: int) -> str:
    return f() * n


class Hook:
    def __init__(self) -> None:
        self.data: dict[str, int] = {"a": 1}
        self.width: int = 2

    def scale(self, x: int, by: int = 2, *, up: bool = False) -> int:
        return x * by if up else x + by

    def mul(self, x: int, by: int = 2) -> int:
        return x * by * self.width

    def go(self: inout[Self]) -> None:
        job = partial(json.dumps, self.data, indent=2)
        print(job())
        print(call(job, 2))
        times = functools.partial(self.mul, by=self.width + 1)
        self.width = 5
        print(times(4), list(map(times, [1, 2])))


def main() -> None:
    n = 4
    inc = partial(add, n)
    print(inc(3), inc(3, 4))
    one = partial(add, 1, c=n + 1)
    print(one(2))
    print(sorted([3, 1, 2], key=partial(add, b=2)))
    print(list(map(partial(add, 5), [1, 2])))

    def dump(value: dict[str, int]) -> str:
        return json.dumps(value, indent=2, sort_keys=True)

    print(dump({"a": 1}))

    def base(value: str) -> int:
        return int(value, base=2)

    print(base("101"))
    Hook().go()
    print(reduce(add, [1, 2], 0))


if __name__ == "__main__":
    main()
