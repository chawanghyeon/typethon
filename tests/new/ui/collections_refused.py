from collections import Counter, UserDict, defaultdict, namedtuple

Point = namedtuple("Point", ["x", "y"])


def size(table: dict[str, int]) -> int:
    return len(table)


def doubled(ways: defaultdict[int, defaultdict[int, int]]) -> None:
    ways[1][1] += ways[0][1]


def main() -> None:
    c = Counter("ab")
    print(size(c))


if __name__ == "__main__":
    main()
