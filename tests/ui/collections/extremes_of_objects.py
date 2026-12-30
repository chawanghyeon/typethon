from dataclasses import dataclass
from fractions import Fraction

from typethon import own


@dataclass
class Rank:
    n: int

    def __lt__(self, other: "Rank") -> bool:
        return self.n < other.n


class Shelf:
    def __init__(self, ranks: own[list[Rank]]) -> None:
        self.ranks = ranks

    def low(self) -> int:
        return min(self.ranks).n


def main() -> None:
    ranks = [Rank(3), Rank(1), Rank(2)]
    print(min(ranks), max(ranks).n)
    pairs = [(Rank(2), "b"), (Rank(2), "a"), (Rank(3), "z")]
    low = min(pairs)
    print(low, max(pairs)[1])
    parts = [(Fraction(1, 2), "b"), (Fraction(1, 3), "a")]
    print(max(parts))


if __name__ == "__main__":
    main()
