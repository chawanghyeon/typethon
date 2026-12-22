from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Item:
    name: str
    size: int


@dataclass
class Store:
    prices: dict[str, int]


def pairs(n: int) -> list[tuple[str, int]]:
    return [("p" * 12 + str(i), i) for i in range(n)]


def lists() -> list[tuple[int, list[int]]]:
    return [(1, [1, 1]), (2, [2])]


def mixed(seed: int, n: int) -> list[int]:
    out: list[int] = []
    r = seed
    for _ in range(n):
        r = (r * 1103515245 + 12345) % 2147483648
        out.append(r % (n // 2))
    return out


def scalars() -> None:
    d = {"a": 1, "b": 2}
    d.update([("b", 20), ("c", 30)])
    d.update([])
    xs = [("x" * 20, 1), ("a", len(d)), ("x" * 20, 5)]
    d.update(xs)
    print(d, xs)
    d.update(pairs(3))
    d.update([(k, len(k)) for k in ["m", "nn", "m"]])
    d.update(zz=1, yy=2)
    d.update({"q": 9}, a=100, r=len(d))
    d.update([("s", 1)], t=2, a=3)
    print(d)
    store = Store({"k" * 15: 1})
    store.prices.update([("k" * 15, 2), ("j", 3)], j=4)
    store.prices.update(pairs(2))
    print(store)
    names = {"a": "v" * 15}
    names.update([("b", "w" * 15), ("a", "u" * 15)], c="t" * 15)
    print(names)
    keyed = {(1, "a"): 1}
    keyed.update([((1, "a"), 2), ((2, "b" * 12), 3)])
    print(keyed)
    floats = {1: 1.5}
    floats.update([(1, 2.5), (2, 0.5)])
    print(floats)


def owned() -> None:
    d: dict[int, list[int]] = {0: []}
    d.update(lists())
    d.update([(3, [3, 3, 3]), (1, [])])
    d.update([(k, [k, k]) for k in range(3, 6)])
    d[2].append(9)
    print(d)
    items: dict[str, Item] = {}
    items.update([("a", Item("n" * 20, 1)), ("b", Item("m", 2))])
    items.update([("a", Item("o" * 20, 3))])
    print(items)
    nested: dict[str, dict[str, int]] = {"x": {"y": 1}}
    nested.update([("x", {"z": 2}), ("w", {})])
    print(nested)


def holes() -> None:
    d: dict[int, str] = {}
    for x in mixed(11, 100):
        if x in d:
            del d[x]
        else:
            d[x] = "s" * 14 + str(x)
        if x % 5 == 0:
            d.update([(x + 1, "u" * 14), (x + 2, "t" * 14), (x, "r" * 14)])
    print(d, len(d))
    e = {i: i for i in range(20)}
    for i in range(0, 20, 2):
        del e[i]
    e.update([(i, -i) for i in range(18, 24)])
    print(e, len(e))


def main() -> None:
    scalars()
    owned()
    holes()


if __name__ == "__main__":
    main()
