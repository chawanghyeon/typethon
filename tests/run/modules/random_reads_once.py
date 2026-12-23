import random
from dataclasses import dataclass, field

from typethon import borrow


@dataclass
class Card:
    rank: int


@dataclass
class Deck:
    held: list[Card] = field(default_factory=list)

    @property
    def cards(self) -> borrow[list[Card]]:
        print("cards")
        return self.held

    @property
    def names(self) -> list[str]:
        print("names")
        return ["ace"]

    @property
    def weights(self) -> list[int]:
        print("weights")
        return [1]


def main() -> None:
    deck = Deck([Card(7)])
    print(random.choice(deck.cards).rank)
    print(random.choice(deck.names))
    print([c.rank for c in random.sample(deck.cards, 1)])
    print(random.sample(deck.names, 1), random.choices(deck.names, k=3))
    print(random.choices(deck.names, weights=deck.weights, k=3))
    print([c.rank for c in random.choices(deck.cards, k=2)])


if __name__ == "__main__":
    main()
