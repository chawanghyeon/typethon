from dataclasses import dataclass

SIZE = len(frozenset({1, 2}))


@dataclass
class Item:
    name: str
    limit: int = SIZE


ITEM = Item("a")


def main() -> None:
    print(ITEM.limit, Item("b").limit)


if __name__ == "__main__":
    main()
