from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class Card(Protocol):
    def rank(self) -> int: ...

    def beats(self, other: Card) -> bool: ...


@dataclass
class Number:
    value: int

    def rank(self) -> int:
        return self.value

    def beats(self, other: Card) -> bool:
        return self.value > other.rank()


@dataclass
class Joker:
    owner: str

    def rank(self) -> int:
        return 100

    def beats(self, other: Card) -> bool:
        return other.rank() != 1


@dataclass
class Hand:
    cards: list[Card]
    kept: dict[str, Card]


def winner(cards: list[Card]) -> int:
    if len(cards) == 0:
        raise ValueError("no cards")
    best = 0
    for i in range(len(cards)):
        if cards[i].beats(cards[best]):
            best = i
    return best


def main() -> None:
    cards: list[Card] = [Number(3), Number(8), Joker("ann"), Number(1)]
    print(winner(cards), [c.rank() for c in cards])
    print(Number(5).beats(Joker("bob")), Joker("bob").beats(Number(1)), cards[1].beats(Number(7)))
    hand = Hand([Number(2)], {"low": Number(1), "high": Joker("cy")})
    print(hand, hand.kept["high"].beats(hand.cards[0]))
    try:
        print(winner([]))
    except ValueError as e:
        print("ValueError", e)


if __name__ == "__main__":
    main()
