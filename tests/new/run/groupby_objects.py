from dataclasses import dataclass
from itertools import chain, groupby


@dataclass
class Item:
    name: str
    size: int


def walked(items: list[Item]) -> None:
    for size, one in groupby(items, key=lambda i: i.size):
        for item in one:
            print(size, item.name)
    for size, two in groupby(items, key=lambda i: i.size):
        print(size, [item.name for item in two])
    for size, four in groupby(items, key=lambda i: i.size):
        print(size, next(four))
    for size, five in groupby(items, key=lambda i: i.size):
        print(size, sum(i.size for i in five))
    for size, three in groupby(items, key=lambda i: i.size):
        print(size, len(list(three)))


def listed(items: list[Item]) -> None:
    for size, one in groupby(items, key=lambda i: i.size):
        got = list(one)
        print(size, got[0].name, len(got))
    for size, two in groupby(items, key=lambda i: i.size):
        print(size, list(two))
    for size, three in groupby(items, key=lambda i: i.size):
        print(len([i for i in three]))
    for size, four in groupby(items, key=lambda i: i.size):
        print(len(list(four)))


def ordered(items: list[Item]) -> None:
    for size, one in groupby(items, key=lambda i: i.size):
        print([i for i in one])
    for size, one in groupby(items, key=lambda i: i.size):
        print(sorted(one, key=lambda i: i.name))


def chained(items: list[Item]) -> None:
    got = list(chain(items, items))
    print(len(got))
    more = [i for i in chain(items, items)]
    print(more)


def main() -> None:
    items = [Item("a", 1), Item("b", 1), Item("c", 2)]
    walked(items)
    listed(items)
    ordered(items)
    chained(items)


if __name__ == "__main__":
    main()
