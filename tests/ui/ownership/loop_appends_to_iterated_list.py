from dataclasses import dataclass


@dataclass
class Item:
    name: str


def main() -> None:
    items = [Item("a"), Item("b")]
    for item in items:
        items.append(item)


if __name__ == "__main__":
    main()
