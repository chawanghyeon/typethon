from functools import total_ordering


@total_ordering
class V:
    def __init__(self, n: int) -> None:
        self.n = n

    def __eq__(self, other: "V") -> bool:
        return self.n == other.n

    def __gt__(self, other: "V") -> bool:
        return self.n > other.n


def main() -> None:
    print(V(1) <= V(2))


if __name__ == "__main__":
    main()
