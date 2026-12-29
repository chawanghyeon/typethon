from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    x: int


class Only:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __lt__(self, other: "Only") -> bool:
        return self.n < other.n

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Only) and self.n == other.n


def main() -> None:
    print((Point(1), 2) < (Point(2), 1))
    print((Only(1), 2) < (Only(2), 1), (Only(1), 2) > (Only(2), 1))
    print((Only(1), 2) <= (Only(2), 1))
    print(len(sorted([(Point(1), 2)])))
    print(sorted([1, 2], key=lambda n: (Point(n), n)))


if __name__ == "__main__":
    main()
