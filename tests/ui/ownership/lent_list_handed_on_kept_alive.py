from dataclasses import dataclass


@dataclass
class Item:
    name: str
    level: int


def main() -> None:
    items = [Item("a", 1), Item("b", 2)]
    kept = [x for x in items if x.level > 5]
    if len(items) > 1:
        other = [x for x in items if x.level > 1]
        kept = other
    items.clear()
    print(kept[0].name)


if __name__ == "__main__":
    main()
