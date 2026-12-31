from collections.abc import Iterator


class Card:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Deck:
    def __init__(self) -> None:
        self.cards: list[Card] = [Card("ace"), Card("two")]

    def __iter__(self) -> Iterator[Card]:
        for card in self.cards:
            yield card

    def named(self) -> Iterator[tuple[int, Card]]:
        for i, card in enumerate(self.cards):
            yield i, card


def new() -> Iterator[Card]:
    yield Card("new")


def main() -> None:
    deck = Deck()
    for card in deck:
        print(card.name)
    for i, card in deck.named():
        print(i, card.name)
    print([card.name for card in new()], [card.name for card in deck])
    found = [card for card in deck if card.name > "b"]
    print(len(found), found[0].name)


if __name__ == "__main__":
    main()
