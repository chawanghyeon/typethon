class Bag:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __bool__(self) -> bool:
        return self.n > 0


def named(first: str | None, last: str | None) -> str:
    return " ".join(filter(None, [first, last]))


def main() -> None:
    print(list(filter(None, ["a", "", "b"])), named("x", None), named("x", "y"))
    print(sum(filter(None, [1, 0, 2])), next(filter(None, [0, 3]), 9))
    for part in filter(None, "a//b".split("/")):
        print(part)
    print([b.n for b in filter(None, [Bag(0), Bag(2)])])
    rows = [[1], []]
    print([len(r) for r in filter(None, rows)])


if __name__ == "__main__":
    main()
