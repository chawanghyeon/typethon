from dataclasses import dataclass

from typethon import borrow


@dataclass
class Item:
    name: str


items = {"a": Item("a")}


def one(key: str) -> borrow[Item | None]:
    global items
    x = items.get(key)
    return x


def two(key: str) -> borrow[Item | None]:
    x = items.get(key)
    if x is None:
        return None
    return x


def three(key: str) -> borrow[Item | None]:
    x = one(key)
    return x or two(key)


def maybe(key: str) -> borrow[Item | None]:
    return items.get(key)


def main() -> None:
    spare = Item("spare")
    x = maybe("a") or spare
    print(x.name)
    print((maybe("b") or spare).name)
    for key in ("a", "b"):
        print(one(key), two(key), three(key))
    found = three("a")
    if found is not None:
        found.name = "changed"
    print(items, one("a"))


if __name__ == "__main__":
    main()
