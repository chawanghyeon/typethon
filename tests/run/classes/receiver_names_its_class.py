from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

from typethon import inout, own

T = TypeVar("T")


class Ring(Generic[T]):
    def __init__(self, limit: int) -> None:
        self.limit: int = limit
        self.items: list[T] = []

    def push(self: inout[Ring[T]], item: own[T]) -> None:
        self.items.append(item)
        if len(self.items) > self.limit:
            del self.items[0]

    def size(self: Ring[T]) -> int:
        return len(self.items)


class Counted(Ring[T]):
    def __init__(self, limit: int) -> None:
        super().__init__(limit)
        self.pushed: int = 0

    def push(self: inout[Counted[T]], item: own[T]) -> None:
        self.pushed += 1
        super().push(item)


@dataclass
class Animal:
    name: str
    age: int = 0

    def grow(self: inout[Animal]) -> None:
        self.age += 1
        print(self.sound(), self.age)

    def sound(self: Animal) -> str:
        return f"{self.name} hums"


@dataclass
class Dog(Animal):
    def sound(self: Dog) -> str:
        return f"{self.name} barks"


def main() -> None:
    words: Ring[str] = Ring(2)
    for word in ["fig", "kiwi", "plum"]:
        words.push(word)
    print(words.items, words.size())
    pairs: Counted[tuple[int, str]] = Counted(1)
    pairs.push((1, "a"))
    pairs.push((2, "b"))
    print(pairs.items, pairs.pushed, pairs.size())
    cat = Animal("cat", 3)
    cat.grow()
    dog = Dog("ace")
    dog.grow()
    print(dog)


if __name__ == "__main__":
    main()
