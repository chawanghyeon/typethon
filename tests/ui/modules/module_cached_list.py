from functools import cache


@cache
def names() -> list[str]:
    return ["a", "b"]
