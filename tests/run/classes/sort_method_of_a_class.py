from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Deck:
    cards: list[int]

    def sort(self: inout[Self], key: int) -> None:
        self.cards.sort(key=lambda c: c % key)


def negated(n: int) -> int:
    return -n


def main() -> None:
    deck = Deck([5, 2, 4, 1])
    deck.sort(key=2)
    print(deck.cards)
    xs = [3, 1, 2]
    xs.sort(key=negated)
    words = ["bb", "a", "ccc"]
    words.sort(key=len, reverse=True)
    print(xs, words)


if __name__ == "__main__":
    main()
