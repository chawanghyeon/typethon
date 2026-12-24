from __future__ import annotations

from dataclasses import dataclass, field
from typing import Self

from typethon import borrow, inout, own


@dataclass
class Item:
    name: str
    price: float
    tags: list[str] = field(default_factory=list)


items = {"foo": Item("Foo", 50.2), "bar": Item("Bar", 62.0, ["x"])}
users = [Item("ann", 1.0), Item("bob", 2.0)]


def find(key: str) -> borrow[Item]:
    global items
    if key not in items:
        raise KeyError(key)
    return items[key]


def maybe(key: str) -> borrow[Item | None]:
    return items.get(key)


def named(name: str) -> borrow[Item | None]:
    global users
    for user in users:
        if user.name == name:
            return user
    return None


def either(key: str, name: str) -> borrow[Item | None]:
    return find(key) if key in items else named(name)


class Store:
    def __init__(self) -> None:
        self.rows: dict[int, Item] = {}
        self.last: Item | None = None

    def add(self: inout[Self], key: int, item: own[Item]) -> None:
        self.rows[key] = item

    def get(self, key: int) -> borrow[Item]:
        return self.rows[key]

    def newest(self) -> borrow[Item | None]:
        return self.last


def first_tag(item: Item) -> str:
    return item.tags[0]


def best(rows: list[Item]) -> borrow[Item]:
    top = rows[0]
    for row in rows:
        if row.price > top.price:
            top = row
    return top


def main() -> None:
    print(find("foo").name, find("foo").price, find("bar").tags)
    find("bar").tags.append("y")
    foo = find("foo")
    foo.price = 9.5
    foo.tags.append("new")
    print(items["foo"], items["bar"].tags)
    print(maybe("nope"), maybe("bar"))
    bob = named("bob")
    if bob is not None:
        bob.price += 1.0
        print(bob.name, bob.price)
    print(named("zed"), users[1].price, either("x", "ann"), either("foo", "ann"))
    try:
        find("zz")
    except KeyError as e:
        print("missing", e)
    store = Store()
    store.add(1, Item("one", 1.0))
    store.get(1).price = 3.0
    one = store.get(1)
    one.tags.append("t")
    print(first_tag(one))
    print(store.rows, store.newest())
    rows = [Item("a", 1.0), Item("b", 5.0), Item("c", 2.0)]
    print([row.name for row in rows], best(rows))


if __name__ == "__main__":
    main()
