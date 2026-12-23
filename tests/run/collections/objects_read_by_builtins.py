from collections import Counter, defaultdict, deque
from collections.abc import Iterator

from typethon import own


class Bag:
    def __init__(self, items: own[list[str]]) -> None:
        self.items: list[str] = items

    def __iter__(self) -> Iterator[str]:
        yield from self.items


def main() -> None:
    d: defaultdict[str, int] = defaultdict(int)
    d["b"] += 1
    d["a"] += 2
    print(sorted(d), max(d), list(d), set(d) == {"a", "b"}, tuple(d))
    print(sorted(d, key=lambda k: -d[k]), min(d, key=lambda k: d[k]))
    c = Counter(["x", "y", "x"])
    print(sorted(c), min(c), sum(c.values()), list(c), ",".join(c))
    q: deque[int] = deque([3, 1, 2])
    print(sorted(q), sum(q), max(q), list(q), sorted(q, reverse=True))
    xs = [0]
    xs.extend(q)
    xs += q
    print(xs)
    bag = Bag(["b", "a"])
    print(sorted(bag), list(bag), max(bag), "-".join(bag), sorted(bag, key=len))
    print(
        max(c, key=lambda k: c[k]),
        min(q, key=lambda n: -n),
        list(enumerate(q)),
        list(zip(q, bag, strict=False)),
        any(x == "a" for x in bag),
    )


if __name__ == "__main__":
    main()
