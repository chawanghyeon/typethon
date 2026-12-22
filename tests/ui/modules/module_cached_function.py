from functools import cache, lru_cache


@cache
def doubled(n: int) -> int:
    return n * 2


@lru_cache
def names() -> list[str]:
    return ["a", "b"]
