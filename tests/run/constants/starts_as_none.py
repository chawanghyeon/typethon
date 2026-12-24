CACHE: dict[str, int] | None = None
LIMIT: float | None = None
LAST: str | None = None
PAIR: tuple[int, str | None] = (1, None)


def cached(name: str) -> int:
    global CACHE
    if CACHE is None:
        CACHE = {"start": 0}
    CACHE[name] = CACHE.get(name, 0) + 1
    return CACHE[name]


def limited(value: float) -> float:
    return value if LIMIT is None else min(value, LIMIT)


def set_limit(value: float | None) -> None:
    global LIMIT
    LIMIT = value


def remember(name: str) -> None:
    global LAST
    LAST = name


def main() -> None:
    print(CACHE is None, limited(9.5), LAST, PAIR)
    print(cached("a"), cached("a"), cached("b"))
    print(CACHE)
    set_limit(2.5)
    print(limited(9.5))
    set_limit(None)
    print(limited(9.5))
    remember("x" * 3)
    remember("y" * 3)
    print(LAST)


if __name__ == "__main__":
    main()
