import time

import tinypkg

COUNT: int = 0
NAME: str = "a"
ITEMS: list[int] = [1]
SEEN: dict[str, int] = {}


def bump(n: int) -> int:
    global COUNT, ITEMS, NAME
    COUNT += n
    ITEMS.append(n)
    NAME = NAME + "b"
    return COUNT


def seen(key: str) -> int | None:
    return SEEN.get(key)


def fail(n: int) -> None:
    bump(n)
    raise ValueError(NAME)


def nested(n: int) -> int:
    before = COUNT
    after: int = tinypkg.call_back("bump", n)
    return after - before


def through(n: int) -> int:
    return nested(n) + nested(n + 1)


def main() -> None:
    global COUNT, SEEN
    COUNT = 5
    first: int = tinypkg.call_back("bump", 2)
    print(first, COUNT, ITEMS, NAME)
    SEEN["a"] = tinypkg.call_back("nested", 3)
    print(tinypkg.call_back("seen", "a"), tinypkg.call_back("seen", "b"))
    for x in ITEMS.copy():
        print(x, through(x), len(ITEMS))
    try:
        tinypkg.call_back("fail", 9)
    except ValueError as e:
        print(e, COUNT, ITEMS)
    COUNT = tinypkg.call_back("bump", COUNT)
    print(COUNT, NAME)
    tinypkg.COUNTING.begin()
    time.sleep(0.1)
    print(tinypkg.COUNTING.end() > 5)
