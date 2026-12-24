from dataclasses import dataclass, field


@dataclass
class Item:
    name: str
    tags: list[str] = field(default_factory=list)


items = {"a": Item("a"), "b": Item("b")}
newest = [Item("n")]


def find(key: str) -> Item:
    return items[key]


def found(key: str) -> Item | None:
    item = items.get(key)
    if item is None:
        return None
    return item


def rename(key: str, name: str) -> Item:
    item = Item(name)
    items[key] = item
    newest[0] = Item(name + "!")
    return items[key]


def last() -> Item:
    return newest[-1]


def fresh(key: str) -> Item:
    if key in items:
        return items[key]
    return Item(key)


def direct(key: str) -> Item | None:
    return items.get(key)


def either(key: str) -> Item | None:
    return direct(key) if key else Item("none")


def again(n: int) -> Item | None:
    return again(n - 1) if n else direct("a")


def main() -> None:
    find("a").tags.append("x")
    b = found("b")
    if b is not None:
        b.name = "B"
    print(rename("c", "C"), last(), fresh("d"), items)
    print(direct("a"), either(""), again(2))


if __name__ == "__main__":
    main()
