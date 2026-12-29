from enum import IntEnum, StrEnum


class Kind(StrEnum):
    A = "a"
    B = "b"


class Level(IntEnum):
    LOW = 1
    HIGH = 9


OPEN = {Kind.A}
ORDER = [Level.LOW, Level.HIGH]
FROZEN = frozenset({Kind.B})


def known(text: str) -> bool:
    return text in list(Kind)


def first(text: str | None) -> bool:
    return text in OPEN


def name(n: int) -> str:
    print("asked", n)
    return "ab"[n]


def main() -> None:
    print(known("a"), known("z"), "b" in [Kind.A, Kind.B], Kind.A in ["a", "z"], "a" in {Kind.A, Kind.B})
    print("a" in OPEN, "b" not in OPEN, "b" in FROZEN, 9 in ORDER, 2 in ORDER, first("a"), first(None))
    asked = name(1)
    print(asked in [Kind.A, Kind.B])
    word = "".join(["a"])
    print([w for w in ["a", "b", word] if w in OPEN], word in (Kind.A, Kind.B))


if __name__ == "__main__":
    main()
