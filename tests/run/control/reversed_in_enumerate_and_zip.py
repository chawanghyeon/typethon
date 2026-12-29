from __future__ import annotations

from collections.abc import Iterator


class Item:
    def __init__(self, name: str, count: int) -> None:
        self.name: str = name
        self.count: int = count


class Stack:
    def __init__(self, items: list[int]) -> None:
        self.items: list[int] = items.copy()

    def __reversed__(self) -> Iterator[int]:
        for i in range(len(self.items) - 1, -1, -1):
            yield self.items[i]


def check_digit(digits: str) -> int:
    total = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(digits)))
    return -total % 10


def numbered(items: list[Item]) -> Iterator[str]:
    for i, item in enumerate(reversed(items), 1):
        yield f"{i}. {item.name} x{item.count}"


def main() -> None:
    print(check_digit("400638133393"), check_digit(""), check_digit("7"))
    for i, c in enumerate(reversed("가b\U0001f600é"), start=5):
        print(i, c)
    items = [Item("nut", 3), Item("bolt", 1), Item("tape", 9)]
    print(*numbered(items))
    for i, item in enumerate(reversed(items)):
        item.count += i
    print([item.count for item in items])
    table = {"a": 1, "b": 2, "c": 3, "d": 4}
    del table["d"], table["b"]
    for i, key in enumerate(reversed(table)):
        print(i, key, table[key])
    print([(i, v) for i, v in enumerate(reversed(table.values()))])
    pairs = [("x", 1), ("y", 2)]
    for i, (name, n) in enumerate(reversed(pairs)):
        print(i, name, n)
    for a, b, c in zip(reversed([1, 2, 3]), "pq", reversed(range(0, 10, 4)), strict=False):
        print(a, b, c)
    print(list(zip([1, 2, 3], reversed((4, 5, 6)), strict=True)))
    try:
        for a, b in zip([1, 2, 3], reversed([4, 5]), strict=True):
            print(a, b)
    except ValueError as e:
        print(e)
    stack = Stack([7, 8])
    print([(i, n) for i, n in enumerate(reversed(stack))])


if __name__ == "__main__":
    main()
