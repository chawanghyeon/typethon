from functools import cache, lru_cache, partial
from operator import itemgetter


class Board:
    @cache
    def sized(self, n: int) -> int:
        return n


@lru_cache(maxsize=4)
def listed(n: int) -> list[int]:
    return [n]


@cache
async def waits(n: int) -> int:
    return n


def add(a: int, b: int, c: int) -> int:
    return a + b + c


def main() -> None:
    print(listed(2), Board().sized(1))
    get = itemgetter(0)
    print(get([1]))
    print(partial(add, a=1)(2, 3))
    print(partial(add, d=1))
    print(partial(round, ndigits=1)(2.25))


if __name__ == "__main__":
    main()
