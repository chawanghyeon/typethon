from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Item:
    name: str
    size: int


def mixed(seed: int, n: int) -> list[int]:
    out: list[int] = []
    r = seed
    for _ in range(n):
        r = (r * 1103515245 + 12345) % 2147483648
        out.append(r % (n // 2))
    return out


def clearing() -> None:
    d = {"a": 1, "b": 2}
    d.clear()
    print(d, len(d), bool(d))
    d["c"] = 3
    d.clear()
    d.clear()
    d["x" * 20] = 4
    print(d)
    names: dict[str, list[str]] = {"k" * 12: ["v" * 12], "j": []}
    del names["j"]
    names.clear()
    names["again"] = ["y" * 15]
    print(names)
    objects: dict[int, Item] = {1: Item("n" * 20, 1)}
    objects.clear()
    print(objects, len(objects))


def last_entries() -> None:
    d = {"a": 1, "b": 2, "c": 3}
    print(d.popitem(), d)
    d["d"] = 4
    del d["a"]
    print(d.popitem(), d, len(d))
    key, value = d.popitem()
    print(key, value, d, bool(d))
    try:
        d.popitem()
    except KeyError as e:
        print("empty", e)
    big: dict[int, str] = {}
    for i in range(40):
        big[i] = "v" * 20 + str(i)
    for i in range(0, 40, 2):
        del big[i]
    print(big.popitem(), len(big))
    while len(big) > 3:
        big.popitem()
    print(big)
    big[100] = "z" * 22
    print(big)
    print(big.popitem()[1])
    print(big)
    lists: dict[str, list[int]] = {"a" * 10: [1, 2], "b" * 10: [3]}
    name, items = lists.popitem()
    items.append(9)
    print(name, items, lists)
    pair = lists.popitem()
    print(pair)
    objects: dict[str, Item] = {"one": Item("x" * 20, 1), "two": Item("y", 2)}
    last = objects.popitem()
    print(last[0], last[1].name, last[1].size, objects)
    empty: dict[str, list[int]] = {}
    try:
        empty.popitem()
    except KeyError:
        print("caught")


def popped() -> None:
    d = {"a": 1, "b": 2}
    print(d.pop("a", 10), d.pop("a", 10), d.pop("z", len(d)), d)
    names = {"k": "v" * 20, "j": "w" * 20}
    print(names.pop("k", "fallback" * 4), names.pop("k", "fallback" * 4), names)
    lists = {"a": [1, 2], "b": [3]}
    got = lists.pop("a", [])
    got.append(7)
    other = lists.pop("a", [5])
    other.append(6)
    print(got, other, lists)
    items = {"i": Item("n" * 20, 1)}
    taken = items.pop("i", Item("d", 0))
    print(taken, items.pop("i", Item("d" * 20, 0)), items)
    maybe = d.pop("b", None)
    print(maybe, d.pop("b", None), d)
    texts = {"p": "q" * 20}
    first = texts.pop("p", None)
    second = texts.pop("p", None)
    print(first, second, texts)
    if first is not None:
        print(first + "!")
    nested = {"a": [1], "b": [2]}
    popped_list = nested.pop("b", None)
    if popped_list is not None:
        popped_list.append(3)
    print(popped_list, nested.pop("zz", None), nested)
    objects = {1: Item("o" * 20, 1)}
    print(objects.pop(1, None), objects.pop(1, None), objects)
    tup = {(1, "a"): "x" * 20}
    print(tup.pop((1, "a"), None), tup.pop((1, "a"), None), tup)


def holes() -> None:
    d: dict[int, str] = {}
    for x in mixed(5, 120):
        if x in d:
            if x % 3 == 0:
                d.pop(x, None)
            else:
                print("popped", d.pop(x, "none"))
        else:
            d[x] = "s" * 14 + str(x)
        if len(d) > 12:
            print(d.popitem())
    print(d, len(d))
    d.clear()
    d[1] = "after clear"
    print(d)
    print(d.popitem())
    print(d)
    e = {i: i for i in range(30)}
    for i in range(0, 30, 3):
        e.pop(i, 0)
    last = e.popitem()
    e[last[0]] = last[1] + 1
    print(e, len(e))


def main() -> None:
    clearing()
    last_entries()
    popped()
    holes()


if __name__ == "__main__":
    main()
