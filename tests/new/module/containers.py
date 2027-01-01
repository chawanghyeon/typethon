from typethon import inout, own

LIMITS: list[int] = [1, 2, 3]
ROOT: dict[str, int] = {"a": 1}


def total(xs: list[int]) -> int:
    return sum(xs)


def doubled(xs: list[float], by: float = 2.0) -> list[float]:
    return [x * by for x in xs]


def swap(pair: tuple[int, str]) -> tuple[str, int]:
    return pair[1], pair[0]


def counted(words: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for word in words:
        out[word] = out.get(word, 0) + 1
    return out


def maybe(x: int | None = None, *, name: str | None = "n") -> str | None:
    return None if x is None else f"{x} {name}"


def add_all(xs: inout[list[int]], more: list[int]) -> None:
    for x in more:
        if x < 0:
            raise ValueError("below zero")
        xs.append(x)


def note(table: inout[dict[str, int]], key: str) -> int:
    table[key] = len(table)
    return table[key]


def rest(first: int, *more: int, **named: str) -> str:
    return f"{first} {more} {named}"


def limited(x: int, limits: list[int] = LIMITS) -> list[int]:
    return [x, *limits]


def kept(xs: own[list[int]]) -> list[int]:
    xs.append(0)
    return xs


def unique(xs: list[int]) -> set[int]:
    return set(xs)


def nested(rows: list[list[int]]) -> list[tuple[int, int]]:
    return [(len(row), sum(row)) for row in rows]


def fine(n: int) -> int:
    return n + 1


def grown(n: int) -> list[int]:
    global LIMITS
    LIMITS.append(n)
    return LIMITS.copy()
