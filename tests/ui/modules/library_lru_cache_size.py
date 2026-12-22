from functools import cache, lru_cache


@lru_cache(maxsize=0)
def f(n: int) -> int:
    return n


@lru_cache(maxsize=4, typed=True)
def g(n: int) -> int:
    return n


@cache()
def h(n: int) -> int:
    return n


def main() -> None:
    print(f(1), g(2), h(3))


if __name__ == "__main__":
    main()
