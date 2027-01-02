import functools
from functools import lru_cache, reduce


@functools.cache
def fib(n: int) -> int:
    return n if n < 2 else fib(n - 1) + fib(n - 2)


@lru_cache(maxsize=3)
def size(text: str, *more: int, twice: bool = False) -> int:
    print("size", text, more, twice)
    return (len(text) + sum(more)) * (2 if twice else 1)


@functools.lru_cache(maxsize=0)
def none(n: int) -> str:
    return "a" * n


@functools.cache
def rows(n: int) -> list[int]:
    print("rows", n)
    return list(range(n))


def main() -> None:
    print(fib(80), fib.cache_info())
    print(size("a"), size("b", 1, 2), size("c", twice=True), size("a"), size("d"), size("b", 1, 2))
    print(size.cache_info())
    size.cache_clear()
    print(size("a"), size.cache_info())
    print(none(2), none(2), none.cache_info())
    a = rows(3)
    b = rows(4)
    print(a, b, rows(3), rows.cache_info().hits)
    empty: list[int] = []
    print(reduce(lambda x, y: x * y, [1, 2, 3, 4]), reduce(lambda x, y: x + str(y), [1, 2], ">"))
    try:
        reduce(lambda x, y: x + y, empty)
    except TypeError as e:
        print(e)


if __name__ == "__main__":
    main()
