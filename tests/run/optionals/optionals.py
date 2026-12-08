from dataclasses import dataclass


@dataclass
class Item:
    name: str
    parent: int | None


def find(xs: list[str], target: str) -> int | None:
    for i in range(len(xs)):
        if xs[i] == target:
            return i
    return None


def first_long(xs: list[str], n: int) -> str | None:
    for x in xs:
        if len(x) > n:
            return x + ""
    return None


def depth(items: list[Item], i: int) -> int:
    d = 0
    at = items[i].parent
    while d < 10:
        if at is None:
            return d
        d += 1
        at = items[at].parent
    return d


def describe(x: int | None) -> str:
    if x is None:
        return "nothing"
    return "got " + str(x * 2)


def rename_pending() -> None:
    pending: list[Item | None] = [Item("x", None), None]
    for it in pending:
        if it is not None:
            it.name += "y"
            it.parent = 5
    first = pending[0]
    if first is not None:
        print(first.name, first.parent, pending[1] is None)


def main() -> None:
    names = ["ann", "bob", "carol"]
    i = find(names, "bob")
    if i is not None:
        print("found", names[i], i + 1)
    j = find(names, "zed")
    print(i, j, j is None, i is None)
    long = first_long(names, 3)
    if long is not None:
        long += "!"
        print(long, len(long))
    else:
        print("none")
    missing = first_long(names, 9)
    print(missing, describe(None), describe(21))
    items = [Item("root", None), Item("a", 0), Item("b", 1)]
    print(depth(items, 2), depth(items, 0))
    slots: list[int | None] = [1, None, 3]
    slots.append(None)
    slots[0] = None
    total = 0
    for s in slots:
        if s is not None:
            total += s
    print(slots, total)
    best: str | None = None
    for n in names:
        if best is None:
            best = n + ""
        else:
            if len(n) > len(best):
                best = n + ""
    print(best)
    maybe: dict[str, int | None] = {"a": 1, "b": None}
    print(maybe)
    k = 3 if len(names) > 5 else None
    print(k)
    rename_pending()
    owned: str | None = "kept"
    if owned is not None:
        names.append(owned)
    print(names)


if __name__ == "__main__":
    main()
