from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field

from typethon import own


@dataclass
class Part:
    name: str
    count: int


class Item(ABC):
    def __init__(self, name: str) -> None:
        self.name: str = name

    @abstractmethod
    def parts(self, times: int) -> Iterator[Part]: ...

    def total(self) -> int:
        return sum(p.count for p in self.parts(1))

    def lines(self) -> Iterator[str]:
        try:
            for p in self.parts(1):
                yield f"{p.name}:{p.count}"
        finally:
            print("closed", self.name)


class Bolt(Item):
    def parts(self, times: int) -> Iterator[Part]:
        yield Part(self.name, times)


class Long(Bolt):
    def parts(self, times: int) -> Iterator[Part]:
        yield from super().parts(times)
        yield Part("washer", times * 2)


class Longest(Long):
    def lines(self) -> Iterator[str]:
        yield "longest"


class Box(Item):
    def __init__(self, name: str, held: own[list[Item]]) -> None:
        super().__init__(name)
        self.held: list[Item] = held

    def parts(self, times: int) -> Iterator[Part]:
        for item in self.held:
            yield from item.parts(times * 2)
        if times > 100:
            raise ValueError("too many")


@dataclass
class Shelf:
    items: list[Item] = field(default_factory=list)

    def all(self) -> Iterator[Part]:
        for item in self.items:
            yield from item.parts(3)


def first(item: Item) -> str:
    for p in item.parts(5):
        return p.name
    return "none"


def main() -> None:
    shelf = Shelf([Bolt("m4"), Long("m5"), Longest("m6"), Box("kit", [Long("m8"), Box("in", [Bolt("m2")])])])
    for item in shelf.items:
        print(item.total(), first(item), [f"{p.name}{p.count}" for p in item.parts(2)])
        for line in item.lines():
            print(line)
            if ":2" in line:
                break
    print(sorted((p.count, p.name) for p in shelf.all()))
    it = shelf.items[1].parts(7)
    print(next(it).name, next(it), next(it, None))
    print(max(p.count for p in shelf.items[3].parts(1)))
    try:
        print(len(list(shelf.items[3].parts(101))))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
