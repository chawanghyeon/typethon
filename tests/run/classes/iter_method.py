from collections.abc import Iterator
from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Card:
    name: str
    tags: list[str]


class Bag:
    def __init__(self, items: own[list[str]]) -> None:
        self.items: list[str] = items

    def __iter__(self) -> Iterator[str]:
        for item in self.items:
            yield item


class Deck:
    def __init__(self) -> None:
        self.cards: list[Card] = []

    def add(self: inout[Self], card: own[Card]) -> None:
        self.cards.append(card)

    def __iter__(self) -> Iterator[Card]:
        for card in self.cards:
            yield card


class Pairs:
    def __init__(self) -> None:
        self.rows: list[tuple[int, str]] = [(1, "a"), (2, "b")]

    def __iter__(self) -> Iterator[tuple[int, str]]:
        for row in self.rows:
            yield row


def main() -> None:
    bag = Bag(["a", "b", "c"])
    for item in bag:
        print(item)
    print([item.upper() for item in bag])
    for i, item in enumerate(bag):
        print(i, item)
    deck = Deck()
    deck.add(Card("ace", ["high"]))
    deck.add(Card("two", []))
    for card in deck:
        print(card)
    print([card.name for card in deck if card.tags])
    for number, letter in Pairs():
        print(number, letter)
    total = 0
    for _ in bag:
        total += 1
    print(total)


if __name__ == "__main__":
    main()
