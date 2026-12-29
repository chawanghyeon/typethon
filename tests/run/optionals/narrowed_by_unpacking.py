from collections import OrderedDict


def pair(name: str) -> tuple[str, int]:
    return name, len(name)


def main() -> None:
    entries: dict[str, int] = {"a": 1, "bb": 2}
    ranks: dict[int, OrderedDict[str, bool]] = {1: OrderedDict([("a", True)])}
    gone: str | None = None
    if len(entries) == 2:
        gone, _ = ranks[1].popitem(last=False)
        if not ranks[1]:
            del ranks[1]
        del entries[gone]
    print(gone, entries, ranks)
    name: str | None = None
    size: int | None = None
    if gone is not None:
        name, size = pair("bb")
        print(entries[name] + size, name.upper())
    first: str | None = None
    if entries:
        first, rest = "x y".split(" ")
        print(first.upper(), rest)
    print(name, size, first)


if __name__ == "__main__":
    main()
