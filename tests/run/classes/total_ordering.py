from dataclasses import dataclass
from functools import total_ordering


@total_ordering
class Money:  # noqa: PLW1641
    def __init__(self, cents: int, label: str) -> None:
        self.cents: int = cents
        self.label: str = label

    def __eq__(self, other: "Money") -> bool:  # type: ignore
        return self.cents == other.cents

    def __lt__(self, other: "Money") -> bool:
        return self.cents < other.cents


@total_ordering
@dataclass
class Rank:
    level: int
    name: str

    def __lt__(self, other: "Rank") -> bool:
        return self.level < other.level


@dataclass
class Plain:
    n: int

    def __lt__(self, other: "Plain") -> bool:
        return self.n < other.n

    def __gt__(self, other: "Plain") -> bool:
        return self.n * 2 > other.n * 2 + 1


def main() -> None:
    a, b = Money(100, "a"), Money(250, "b")
    print(a < b, a <= b, a > b, a >= b, a == b, a != b)
    print(a <= Money(100, "z"), a >= Money(100, "z"), a > Money(100, "z"))
    r1, r2 = Rank(1, "a"), Rank(1, "b")
    print(r1 < r2, r1 <= r2, r1 > r2, r1 >= r2, r1 == r2)
    p, q = Plain(1), Plain(2)
    print(p < q, q > p, p > q)


if __name__ == "__main__":
    main()
