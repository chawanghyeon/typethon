def split(xs: list[int]) -> dict[str, list[int]]:
    parts = {"even": [], "odd": []}
    for x in xs:
        parts["odd" if x % 2 else "even"].append(x)
    return parts


def rows(words: list[str]) -> list[list[str]]:
    out = [[] for _ in range(3)]
    for i, word in enumerate(words):
        out[i % 3].append(word)
    pair = [[], []]
    pair[0].append(1)
    print(pair)
    return out


def order(names: list[str], pairs: list[tuple[str, str]]) -> list[str]:
    blocked = {name: [] for name in names}
    free = {name: set() for name in names}
    counts = {name: {} for name in names}
    for a, b in pairs:
        blocked[a].append(b)
        free[b].add(a)
        inner = counts[a]
        inner[b] = inner.get(b, 0) + 1
    print(counts)
    return [n for n in names if not blocked[n] and free[n]]


def main() -> None:
    print(split([1, 2, 3]), rows(["a", "b", "c", "d"]))
    print(order(["a", "b"], [("a", "b"), ("a", "b")]))


if __name__ == "__main__":
    main()
