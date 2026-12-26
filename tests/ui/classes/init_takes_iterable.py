from collections.abc import Iterable, Mapping


class Queue:
    def __init__(self, names: Iterable[str], sizes: Mapping[str, int]) -> None:
        self.names: tuple[str, ...] = tuple(names)
        self.total: int = sum(sizes.values())

    def grow(self, n: int) -> None:
        self.total += n


def main() -> None:
    q = Queue([name for name in "ab"], {"a": 1})
    q.grow(2)
    print(q.names, q.total)


if __name__ == "__main__":
    main()
