from dataclasses import dataclass, field


@dataclass
class Item:
    name: str
    price: int
    note: str = field(default="", compare=False)
    secret: str = field(default="hidden", repr=False)
    tags: list[str] = field(default_factory=list, compare=False, repr=False)


@dataclass(eq=False)
class Handle:
    name: str
    size: int = 0


def main() -> None:
    a = Item("a", 1, "first", "s1")
    b = Item("a", 1, "second", "s2")
    c = Item("a", 2)
    print(a, b)
    print(a == b, a == c, a != c)
    print(repr(c), c.secret, c.tags)
    items = [a, c]
    print(items, items == [b, Item("a", 2)])
    h = Handle("h", 3)
    print(h, h.size)


if __name__ == "__main__":
    main()
