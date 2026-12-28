from dataclasses import dataclass

from typethon import inout


@dataclass
class Card:
    name: str


@dataclass
class Box:
    held: Card


def exchange(shelf: list[Card], box: inout[Box]) -> None:
    card = Card("new")
    print(card)
    card = shelf[0]
    card, box.held = box.held, card
    print(card)


def main() -> None:
    shelf = [Card("a"), Card("b")]
    box = Box(Card("held"))
    exchange(shelf, box)
    print(shelf, box)


if __name__ == "__main__":
    main()
