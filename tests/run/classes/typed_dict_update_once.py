from typing import NotRequired, TypedDict

from typethon import borrow


class Pair(TypedDict):
    a: int
    b: int
    note: NotRequired[str]


class Holder:
    def __init__(self) -> None:
        self.pair: Pair = {"a": 1, "b": 2}

    @property
    def seen(self) -> borrow[Pair]:
        print("seen")
        return self.pair


class Shelf:
    def __init__(self) -> None:
        self.holders: list[Holder] = [Holder(), Holder()]

    def at(self, i: int) -> borrow[Holder]:
        print("at", i)
        return self.holders[i]


def worked(n: int) -> int:
    print("worked", n)
    return n


def main() -> None:
    m: Pair = {"a": 1, "b": 2}
    m.update({"a": m["b"], "b": m["a"]})
    print(m)
    m.update({"note": "x" * m["a"], "a": m["a"] + m["b"], "b": worked(7)})
    print(m)
    n = 5
    m.update({"b": m["a"], "a": n})
    print(m)
    shelf = Shelf()
    shelf.at(1).pair.update({"a": worked(8), "b": worked(9)})
    shelf.at(0).pair.update({"a": worked(10)})
    holder = Holder()
    holder.seen.update({"b": worked(11), "note": "y"})
    print(holder.pair)
    print(shelf.holders[0].pair, shelf.holders[1].pair)
    m.update({})
    print(m)


if __name__ == "__main__":
    main()
