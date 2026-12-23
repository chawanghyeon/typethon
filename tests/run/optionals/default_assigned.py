from typing import Self

from typethon import inout, own


class Cache:
    def __init__(self) -> None:
        self.text: str | None = None
        self.rows: list[int] | None = None
        self.builds: int = 0

    def read(self: inout[Self]) -> str:
        if self.text is None:
            self.builds += 1
            self.text = "built" * self.builds
        return self.text.upper()

    def total(self: inout[Self]) -> int:
        if self.rows is None:
            self.rows = [1, 2, 3]
        self.rows.append(4)
        return sum(self.rows)


class Node:
    def __init__(self, value: int, after: own["Node | None"] = None) -> None:
        self.value: int = value
        self.after: Node | None = after


def titled(name: str | None, count: int | None = None) -> str:
    if name is None:
        name = "nobody"
    if count is None:
        count = len(name)
    else:
        count = count + 1
    return name.title() + str(count + 1)


def picked(flag: int, a: int | None) -> int:
    if a is None:
        if flag == 0:
            return -1
        elif flag == 1:
            a = 10
        else:
            a = 20
    return a * 2


def either(v: int | str | None) -> str:
    if v is None:
        v = "none"
    elif isinstance(v, int):
        v = str(v)
    return v.upper()


def again(x: int | None) -> int:
    if x is None:
        x = 1
    total = 0
    for i in range(3):
        if x is None:
            x = 100
        total += x
        x = None if i == 0 else i
    return total if x is None else total + x


def walk(first: Node | None) -> int:
    total = 0
    node = first
    while node is not None:
        total += node.value
        node = node.after
    return total


def rows(given: list[str] | None = None) -> list[str]:
    found = ["x"] if given is None else list(given)
    return [r + "!" for r in found]


def main() -> None:
    cache = Cache()
    print(cache.read(), cache.read(), cache.builds, cache.total(), cache.total())
    print(titled(None), titled("ann", 4), titled("bo", None))
    print(picked(0, None), picked(1, None), picked(2, None), picked(0, 4))
    print(either(None), either(3), either("q"))
    print(again(None), again(5), walk(Node(1, Node(2))), rows(), rows(["a", "b"]))


if __name__ == "__main__":
    main()
