from dataclasses import dataclass

from typethon import inout


@dataclass
class Card:
    name: str


@dataclass
class Box:
    held: Card


def exchange(box: inout[Box]) -> None:
    made = Card("made")
    card = Card("new")
    print(card)
    card = made
    card, box.held = box.held, card
    print(card, made)


def main() -> None:
    box = Box(Card("held"))
    exchange(box)
    print(box)


if __name__ == "__main__":
    main()
