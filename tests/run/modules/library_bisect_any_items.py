from bisect import bisect, bisect_left, bisect_right, insort, insort_left, insort_right
from dataclasses import dataclass


@dataclass
class Entry:
    rank: int
    label: str


def rank_of(entry: Entry) -> int:
    return entry.rank


def second(pair: tuple[str, int]) -> int:
    return pair[1]


def strings() -> None:
    names = ["ann", "bob", "bob", "dee", "eve"]
    print(bisect_left(names, "bob"), bisect_right(names, "bob"), bisect(names, "carl"), bisect_left(names, "zed"))
    insort(names, "cat")
    insort_left(names, "bob")
    insort_right(names, "ann")
    print(names)
    floats = [0.5, 1.5, 2.5]
    print(bisect(floats, 1.5), bisect_left(floats, 1.5), bisect(floats, 9.0, 1, 2))
    pairs = [(1, "a"), (2, "b"), (4, "d")]
    insort(pairs, (3, "c"))
    print(pairs, bisect_left(pairs, (2, "b")), bisect_right(pairs, (2, "b")))


def keyed() -> None:
    entries = [Entry(1, "low"), Entry(5, "mid"), Entry(9, "high")]
    print(bisect_left(entries, 5, key=rank_of), bisect_right(entries, 5, key=rank_of), bisect(entries, 6, key=rank_of))
    insort(entries, Entry(7, "new"), key=rank_of)
    insort_left(entries, Entry(5, "left"), key=rank_of)
    insort_right(entries, Entry(5, "right"), key=rank_of)
    print(entries)
    table = [("x", 10), ("y", 20), ("z", 30)]
    print(bisect_left(table, 20, key=second), bisect(table, 25, 0, 3, key=second))
    insort(table, ("w", 25), key=second)
    print(table)
    print(bisect_left(table, 3, key=lambda pair: len(pair[0]) * 3))


def main() -> None:
    strings()
    keyed()


if __name__ == "__main__":
    main()
