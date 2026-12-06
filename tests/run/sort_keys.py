from dataclasses import dataclass


@dataclass
class Item:
    name: str
    price: float
    stock: int


def by_stock(i: Item) -> int:
    print("key", i.name)
    return i.stock


def main() -> None:
    items = [Item("pen", 1.5, 10), Item("ink", 3.0, 0), Item("pad", 1.5, 4), Item("cap", 0.5, 4)]
    pairs = [(str(i.name), i.price) for i in items]
    print(sorted(pairs, key=lambda p: p[1]), sorted(pairs, key=lambda p: p[1], reverse=True))
    print([str(i.name) for i in sorted([Item(i.name.upper(), i.price, 0) for i in items], key=lambda i: -i.price)])
    items.sort(key=lambda i: (-i.stock, str(i.name)))
    print([str(i.name) for i in items])
    items.sort(key=by_stock)
    print([str(i.name) for i in items])
    print(max(items, key=lambda i: i.price).name, min(items, key=lambda i: i.stock).name)
    print(max(items, key=lambda i: i.stock).name, min(items, key=by_stock).name)
    words = ["banana", "Apple", "cherry", "date"]
    print(sorted(words, key=lambda w: w.lower()), sorted(words, key=len), max(words, key=len))
    print(sorted([3, -1, 2, -5], key=abs), min([w.upper() for w in words if "a" in w], key=lambda w: w[-1]))
    x = 10
    print(sorted([1, 2, 3], key=lambda v: abs(v - x)), sorted([1.5, -0.0, 0.0], key=lambda f: -f))
    groups = [[3, 1], [2], [5, 0, 1]]
    groups.sort(key=lambda g: g[-1], reverse=True)
    print(groups)
    for _ in range(2):
        ranked = sorted(words, key=lambda w: (len(w), w.lower()))
        print(ranked[0], max(words, key=lambda w: w[0]))


if __name__ == "__main__":
    main()
