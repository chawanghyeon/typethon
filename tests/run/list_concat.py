from dataclasses import dataclass


def main() -> None:
    xs = [1, 2]
    ys = [3]
    zs = xs + ys
    print(zs, xs, ys)
    xs += ys
    xs += [4, 5]
    print(xs)
    words = ["a"] + ["b", "c"]  # noqa: RUF005
    words += words.copy()
    words = words + []  # noqa: RUF005
    print(words)
    empty: list[int] = []
    print(empty + empty, len(xs + empty))
    total: list[int] = []
    for i in range(5):
        total += [i, i * i]
    print(total)
    pairs = [(1, "a")] + [(2, "b")]  # noqa: RUF005
    print(pairs)
    maybe: list[int | None] = [None]
    maybe += [3]
    print(maybe)
    print([1.5] + [2.5])  # noqa: RUF005
    places()


@dataclass
class Bag:
    items: list[str]


def places() -> None:
    bag = Bag(["a"])
    bag.items += ["b"]
    groups = {"k": [1]}
    groups["k"] += [2, 3]
    grid = [[1], [2]]
    grid[0] += [9]
    print(bag.items, groups, grid)


if __name__ == "__main__":
    main()
