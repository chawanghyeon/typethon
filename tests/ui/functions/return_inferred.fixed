import asyncio
from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Item:
    name: str
    price: int


class Cart:
    def __init__(self, owner: str) -> None:
        self.owner: str = owner
        self.items: list[Item] = []

    def summary(self) -> str:
        return f"{self.owner}: {self.count()} items, {self.total()} total"

    def count(self) -> int:
        return len(self.items)

    def total(self) -> int:
        return sum([item.price for item in self.items])

    def add(self: inout[Self], name: str, price: int) -> None:
        self.items.append(Item(name, price))

    def names(self) -> list[str]:
        return [item.name for item in self.items]

    def cheapest(self) -> Item:
        first = self.items[0]
        return Item(first.name, first.price)


def shout(word: str) -> str:
    return word.upper() + "!"


def evens(xs: list[int]) -> list[int]:
    return [x for x in xs if x % 2 == 0]


def sign(n: int) -> str:
    if n > 0:
        return "positive"
    if n < 0:
        return "negative"
    return "zero"


def countdown(n: int) -> str:
    if n <= 0:
        return "liftoff"
    return countdown(n - 1)


def factorial(n: int) -> int:
    if n <= 1:
        return 1
    return n * factorial(n - 1)


def make_cart(owner: str) -> Cart:
    cart = Cart(owner)
    cart.add("pen", 3)
    cart.add("book", 12)
    cart.add("cup", 5)
    return cart


def pair(a: int, b: str) -> tuple[int, str]:
    return (a, b)


def log(message: str) -> None:
    print("log:", message)


async def fetch(n: int) -> str:
    await asyncio.sleep(0)
    return f"item {n}"


async def fetch_all(count: int) -> list[str]:
    out = []
    for i in range(count):
        out.append(await fetch(i))
    return out


async def main() -> None:
    cart = make_cart("ann")
    print(cart.summary())
    print(cart.names())
    print(cart.cheapest())
    print(shout("hi"), evens([1, 2, 3, 4]))
    print(sign(3), sign(-1), sign(0))
    print(countdown(3), factorial(5), pair(1, "x"))
    log("done")
    print(await fetch(7))
    print(await fetch_all(3))


if __name__ == "__main__":
    asyncio.run(main())
