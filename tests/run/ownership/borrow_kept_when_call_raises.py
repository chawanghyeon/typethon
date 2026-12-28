import asyncio
from dataclasses import dataclass, field

from typethon import borrow, inout


@dataclass
class Item:
    name: str
    tags: list[str] = field(default_factory=list)


@dataclass
class Shelf:
    items: dict[str, Item]
    spare: Item | None = None

    def need(self, key: str) -> borrow[Item]:
        if key not in self.items:
            raise ValueError(f"no {key}")
        return self.items[key]

    def extra(self, wanted: bool) -> borrow[Item | None]:
        if not wanted:
            raise LookupError("not wanted")
        return self.spare

    async def fetched(self, key: str) -> borrow[Item]:
        await asyncio.sleep(0)
        return self.need(key)


def pick(items: list[Item], at: int) -> borrow[Item]:
    if at >= len(items):
        raise IndexError(f"no item {at}")
    return items[at]


def in_a_loop(items: list[Item]) -> None:
    chosen = pick(items, 0)
    for at in [9, 1, 7, 0]:
        try:
            chosen = pick(items, at)
        except IndexError as e:
            print("failed", e)
        print(at, chosen.name, chosen.tags)


def in_a_finally(shelf: Shelf, keys: list[str]) -> int:
    found = shelf.need(keys[0]).tags
    size = len(found)
    try:
        for key in keys:
            found = shelf.need(key).tags
            size = max(size, len(found))
    finally:
        print("last", found, size)
    return size


def maybe_none(shelf: Shelf) -> None:
    held = shelf.extra(True)
    for wanted in [False, True, False]:
        try:
            held = shelf.extra(wanted)
        except LookupError as e:
            print("failed", e)
        print(None if held is None else held.name)


def changed_through(items: inout[list[Item]]) -> None:
    chosen = pick(items, 0)
    chosen.tags.append("kept")
    try:
        chosen = pick(items, 5)
    except IndexError:
        chosen = pick(items, 1)
    chosen.name += "!"


async def awaited() -> None:
    shelf = Shelf({"cup": Item("cup"), "pen": Item("pen")})
    found = await shelf.fetched("cup")
    for key in ["hat", "pen", "bag"]:
        try:
            found = await shelf.fetched(key)
        except ValueError as e:
            print("missing", e)
        print(key, found.name)


def main() -> None:
    items = [Item("ann", ["a"]), Item("bob", ["b", "c"])]
    in_a_loop(items)
    shelf = Shelf({"cup": Item("cup", ["red"]), "pen": Item("pen", ["a", "b"])}, Item("spare"))
    print(in_a_finally(shelf, ["cup", "pen"]))
    try:
        print(in_a_finally(shelf, ["pen", "cup", "hat"]))
    except ValueError as e:
        print("caught", e)
    maybe_none(shelf)
    maybe_none(Shelf({}))
    changed_through(items)
    print(items)
    asyncio.run(awaited())


if __name__ == "__main__":
    main()
