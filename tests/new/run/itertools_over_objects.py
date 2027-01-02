import itertools
from dataclasses import dataclass
from itertools import chain, groupby, islice, product


@dataclass
class Item:
    name: str
    size: int


def main() -> None:
    items = [Item("a", 1), Item("b", 1), Item("c", 2)]
    for item in chain(items, [Item("d", 3)]):
        print(item.name)
    for size, group in groupby(sorted(items, key=lambda i: i.size), key=lambda i: i.size):
        print(size, [one.name for one in group])
    for item in islice(items, 2):
        print(item)
    for a, b in itertools.combinations(items, 2):
        print(a.name, b.name)
    for a, n in product(items, [1, 2]):
        print(a.name, n)
    print(items[0])


if __name__ == "__main__":
    main()
