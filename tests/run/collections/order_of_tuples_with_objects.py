from __future__ import annotations

import functools
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True, order=True)
class Rank:
    size: int
    name: str


@functools.total_ordering
class Version:  # noqa: PLW1641
    def __init__(self, text: str) -> None:
        self.parts: list[int] = [int(p) for p in text.split(".")]

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Version) and self.parts == other.parts

    def __lt__(self, other: Version) -> bool:
        if len(self.parts) != len(other.parts):
            raise ValueError(f"{len(self.parts)} and {len(other.parts)} parts")
        return self.parts < other.parts

    def __repr__(self) -> str:
        return ".".join(map(str, self.parts))


def best(counts: list[int]) -> tuple[Fraction, int, int] | None:
    found: tuple[Fraction, int, int] | None = None
    for i, n in enumerate(counts):
        entry = (Fraction(1, n), n, i)
        if found is None or entry < found:
            found = entry
    return found


def compared(a: str, b: str) -> str:
    try:
        return f"{(Version(a), 1) < (Version(b), 1)} {(Version(a), 1) >= (Version(b), 0)}"
    except ValueError as e:
        return str(e)


def main() -> None:
    print(best([3, 2, 5, 5]))
    print((Rank(1, "a"), 2) <= (Rank(1, "a"), 3), (Rank(1, "a"), 2) > (Rank(1, "b"), 0))
    rows = [(Fraction(1, 2), "b"), (Fraction(1, 3), "z"), (Fraction(1, 2), "a")]
    print(sorted(rows), sorted(rows, reverse=True), rows[0] > rows[1])
    names = ["x", "yy", "z", "ab"]
    print(sorted(names, key=lambda s: (Rank(-len(s), s), s)), max(names, key=lambda s: (Rank(len(s), s), 0)))
    print(compared("1.2", "1.10"), compared("1.2", "1.2"), compared("1", "1.0"))
    lists = [[Version("2.0"), Version("1.0")], [Version("2.0")], [Version("1.9"), Version("3.0")]]
    lists.sort()
    print(lists)
    try:
        print(sorted([(Version("1"), 0), (Version("1.0"), 0)], key=lambda row: (Version(str(row[1])), 1)))
    except ValueError as e:
        print("not sorted:", e)


if __name__ == "__main__":
    main()
