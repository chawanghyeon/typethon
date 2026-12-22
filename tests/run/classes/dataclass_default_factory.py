from dataclasses import dataclass, field

LIMIT = 4


@dataclass
class Item:
    name: str
    qty: int = 1


@dataclass
class Cart:
    owner: str
    items: list[Item] = field(default_factory=list)
    seen: set[str] = field(default_factory=set)
    prices: dict[str, int] = field(default_factory=dict)
    first: Item = field(default_factory=lambda: Item("none"))
    limit: int = field(default_factory=lambda: 2 * LIMIT)
    note: str = field(default_factory=str)


def main() -> None:
    a = Cart("a")
    b = Cart("b")
    a.items.append(Item("pen", 2))
    a.seen.add("pen")
    a.prices["pen"] = 3
    a.first.qty = 7
    print(a)
    print(b)
    print(a == b)
    c = Cart("c", [Item("cup")], limit=1)
    print(c)
    print(len(a.items), len(b.items), len(c.items))


if __name__ == "__main__":
    main()
