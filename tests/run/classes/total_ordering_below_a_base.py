from dataclasses import dataclass
from functools import total_ordering


class Loose:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __le__(self, other: "Loose") -> bool:
        print("loose")
        return self.n <= other.n + 10


@total_ordering
class Strict(Loose):  # noqa: PLW1641
    def __eq__(self, other: object) -> bool:
        return isinstance(other, Strict) and self.n == other.n

    def __lt__(self, other: "Strict") -> bool:
        return self.n < other.n


@dataclass
class Size:
    width: int

    def __lt__(self, other: "Size") -> bool:
        return self.width < other.width


@total_ordering
class Shirt(Size):
    pass


def main() -> None:
    a, b = Strict(5), Strict(1)
    print(a < b, a > b, a == b)
    print(a <= b)
    print(a >= b)
    c, d = Shirt(3), Shirt(4)
    print(c < d, c <= d, c > d, c >= d, c <= Shirt(3))


if __name__ == "__main__":
    main()
