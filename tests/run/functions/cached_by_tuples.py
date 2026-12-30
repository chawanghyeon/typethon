from functools import cache, lru_cache


@cache
def ways(n: int, coins: tuple[int, ...]) -> int:
    if n == 0:
        return 1
    if n < 0 or not coins:
        return 0
    return ways(n - coins[0], coins) + ways(n, coins[1:])


@lru_cache(maxsize=2)
def split(text: str, sep: str = ",", most: int | None = None) -> tuple[str, ...]:
    print("split", text, most)
    parts = text.split(sep)
    return tuple(parts if most is None else parts[:most])


@cache
def spot(at: tuple[int, int], name: str | None) -> tuple[str, float] | None:
    print("spot", at, name)
    return None if name is None else (name * at[0], at[1] / 2)


@cache
def digest(data: bytes) -> int:
    print("digest", len(data))
    return sum(data)


def main() -> None:
    print(ways(127, (25, 10, 5, 1)))
    a = split("a,b,c")
    print(a, split("a,b,c"), split("a,b,c", most=2), split("a b", " "), split("a,b,c"))
    print(spot((2, 3), "x"), spot((2, 3), "x"), spot((2, 3), None), spot((2, 3), None))
    print(digest(b"ab"), digest(b"ab"))


if __name__ == "__main__":
    main()
