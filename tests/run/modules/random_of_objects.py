import copy
import random
from dataclasses import dataclass

from typethon import borrow


@dataclass
class Card:
    rank: int


def draw(cards: list[Card]) -> borrow[Card]:
    return random.choice(cards)


def deal(cards: list[Card]) -> list[Card]:
    return copy.deepcopy(random.sample(cards, 2))


def fine(words: list[str]) -> str:
    return random.choice(words)


def main() -> None:
    print(draw([Card(1)]).rank, len(deal([Card(1), Card(2)])), fine(["a"]))


if __name__ == "__main__":
    main()
