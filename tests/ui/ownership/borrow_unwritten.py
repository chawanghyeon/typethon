import asyncio
from dataclasses import dataclass, field


@dataclass
class Item:
    name: str
    n: int = 0


@dataclass
class Shelf:
    items: list[Item] = field(default_factory=list)

    @property
    def first(self) -> Item:
        return self.items[0]

    def find(self, name: str) -> Item | None:
        for item in self.items:
            if item.name == name:
                return item
        return None

    async def later(self) -> Item:
        await asyncio.sleep(0)
        return self.items[-1]


def largest(items: list[Item]) -> Item:
    top = items[0]
    for item in items:
        if item.n > top.n:
            top = item
    return top


async def main() -> None:
    shelf = Shelf([Item("a", 1), Item("b", 2)])
    found = shelf.find("a")
    if found is not None:
        found.n = 7
    largest(shelf.items).name = "top"
    held = await shelf.later()
    held.n += 1
    print(shelf.first, shelf)


if __name__ == "__main__":
    asyncio.run(main())
