from collections.abc import Iterator


def lengths(xs: list[int], times: int) -> Iterator[int]:
    for _ in range(times):
        yield len(xs)


def count(first: int, times: int) -> Iterator[int]:
    for k in range(times):
        yield first + k


class Pile:
    def __init__(self) -> None:
        self.items: list[int] = [1]

    def grow(self, other: list[int]) -> Iterator[int]:
        yield len(other)


def main() -> None:
    xs = [1]
    xs.extend(lengths(xs, 3))
    xs.extend(lengths(times=2, xs=xs))
    xs += lengths(xs, 2)
    pile = Pile()
    other = Pile()
    pile.items.extend(other.grow(pile.items))
    pairs = [(1, 2)]
    pairs.extend(zip(xs, lengths(xs, 2)))
    pairs.extend(enumerate(count(3, 2)))
    xs.extend(count(len(xs), 2))
    xs.extend(reversed(xs))
    xs.extend(range(len(xs)))
    xs.extend([*lengths(xs, 2)])
    print(xs, pile.items, pairs)


if __name__ == "__main__":
    main()
