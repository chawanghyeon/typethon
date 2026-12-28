from typing import TypedDict


class Card(TypedDict):
    title: str
    pages: int


def shown(card: Card) -> str:
    return f"{card['title']} has {card['page']} pages"


def single(card: Card) -> str:
    return f'{card["titel"]} is a title'


def spread(card: Card) -> str:
    return f"""{card["title"]} has {card["page"]} pages"""


def plain(card: Card) -> int:
    return card["page"]


def looked_up(found: dict[str, int]) -> str:
    return f'{found.size}'


def looked_up_again(found: dict[str, int]) -> str:
    return f"{found.size}"


def main() -> None:
    card: Card = {"title": "atlas", "pages": 90}
    print(shown(card), single(card), spread(card), plain(card), looked_up({"size": 2}), looked_up_again({"size": 3}))


if __name__ == "__main__":
    main()
