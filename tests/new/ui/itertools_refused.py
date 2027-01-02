import itertools
from dataclasses import dataclass


@dataclass
class Item:
    name: str
    size: int


def kept(items: list[Item]) -> list[Item]:
    return list(itertools.chain(items, items))


def main() -> None:
    items = [Item("a", 1)]
    for item in itertools.chain(items, items):
        items.append(item)
    for item in itertools.chain(items):
        item.size = 4
    both = list(itertools.chain(items, items))
    items.clear()
    print(both)
    a, b = itertools.tee([1, 2])
    print(itertools.nothing(3))
    print(itertools.zip_longest([1], [2], fill=3))
    print(list(itertools.chain([1], ["a"])))


if __name__ == "__main__":
    main()
