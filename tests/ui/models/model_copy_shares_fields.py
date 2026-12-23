from pydantic import BaseModel


class Tag(BaseModel):
    name: str


class Card(BaseModel):
    title: str
    tags: list[Tag]


def renamed(card: Card) -> Card:
    return card.model_copy(update={"title": "new"})


def doubled(card: Card) -> list[Card]:
    return [card.model_copy(), card.model_copy(deep=True)]


def main() -> None:
    card = Card(title="old", tags=[Tag(name="a")])
    print(renamed(card).title, len(doubled(card)), card.title)


if __name__ == "__main__":
    main()
