from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Item:
    name: str
    size: int


@dataclass
class Store:
    stock: dict[str, int]


def lists() -> dict[str, list[int]]:
    return {"a": [1], "z": []}


def items() -> dict[int, Item]:
    return {1: Item("o" * 20, 1), 2: Item("p", 2)}


def mixed(seed: int, n: int) -> list[int]:
    out: list[int] = []
    r = seed
    for _ in range(n):
        r = (r * 1103515245 + 12345) % 2147483648
        out.append(r % (n // 2))
    return out


def plain() -> None:
    d = {"a": 1, "b": 2}
    e = {"b": 20, "c": 30}
    merged = d | e
    merged["a"] = 100
    print(merged, d, e)
    print(e | d, d | {})
    d |= e
    d |= {"d": len(d), "a": d["b"]}
    d |= d
    d |= {}
    print(d, e)
    print((d | e) == (e | d), d | e == d, len(d | {"q": 1}))
    store = Store({"x" * 20: 1})
    store.stock |= {"y" * 20: 2, "x" * 20: 3}
    print(store, store.stock | {"z": 4})
    names = {"k" * 15: "v" * 15} | {"j" * 15: "w" * 15, "k" * 15: "u" * 15}
    names |= {"j" * 15: "t" * 15}
    print(names)
    pairs = {(1, "a" * 12): 1, (2, "b"): 2} | {(1, "a" * 12): 3}
    print(pairs)


def owned() -> None:
    both = lists() | {"b": [2], "a": [9, 9]}
    both["a"].append(5)
    both["b"].append(6)
    print(both)
    both |= {"c": [3]}
    both |= lists()
    both["c"].append(4)
    print(both)
    objects = items() | {2: Item("q" * 20, 3), 3: Item("r", 4)}
    objects[1].size += 10
    print(objects)
    objects |= items()
    print(objects, len(objects))
    nested = {"m": {"k": [1]}} | {"n": {"j": [2]}}
    nested["m"]["k"].append(3)
    print(nested)


def holes() -> None:
    left: dict[int, str] = {}
    right: dict[int, str] = {}
    for x in mixed(3, 100):
        if x in left:
            del left[x]
        else:
            left[x] = "l" * 14 + str(x)
        if x % 3 == 0:
            right[x + 1] = "r" * 14 + str(x)
        if x % 7 == 0 and x + 1 in right:
            del right[x + 1]
    print(left, right, len(left), len(right))
    union = left | right
    print(union, len(union))
    left |= right
    print(left == union, left)
    right |= left | right
    print(right == union, len(right))
    kept = items()
    del kept[1]
    kept |= {1: Item("s" * 20, 5)}
    print(kept)


def main() -> None:
    plain()
    owned()
    holes()


if __name__ == "__main__":
    main()
