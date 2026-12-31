class Key:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __hash__(self) -> int:
        return self.n

    def __repr__(self) -> str:
        return f"Key({self.n})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Key) and self.n == other.n


def main() -> None:
    big = 1 << 61
    edges = {-1, -2, -big, big}
    print(len(edges), -big in edges, sorted(edges))
    for n in (1 - big, -big, -big - 1, 2 - big, big - 1, big, -4 * (big - 1)):
        print(n, hash(n))
    least = -9223372036854775807
    keys = {Key(-1), Key(-2), Key(least), Key(least - 1)}
    print(len(keys), Key(-1) in keys, Key(least) in keys, hash(Key(-1)))
    table = {Key(-1): 1, Key(least): 2}
    print(table[Key(-1)], table[Key(least)], len(table))


if __name__ == "__main__":
    main()
