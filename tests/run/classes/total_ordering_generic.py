from functools import total_ordering
from typing import Generic, TypeVar

from typethon import own

T = TypeVar("T")


@total_ordering
class Ranked(Generic[T]):  # noqa: PLW1641
    def __init__(self, rank: int, value: own[T]) -> None:
        self.rank: int = rank
        self.value: T = value

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Ranked) and self.rank == other.rank

    def __lt__(self, other: "Ranked[T]") -> bool:
        return self.rank < other.rank


def main() -> None:
    one, two = Ranked(1, "a"), Ranked(2, "b")
    print(one < two, one > two, one <= two, one >= two, one == two, one != two)
    three, four = Ranked(4, [1, 2]), Ranked(4, [3])
    print(three <= four, three >= four, three > four, three == four)


if __name__ == "__main__":
    main()
