from dataclasses import dataclass


@dataclass
class Item:
    n: int


def main() -> None:
    items: list[Item] = []
    last = [Item(0)]
    for k in range(3):
        found = [Item(k)]
        items.extend(found)
        for _ in range(2):
            more = [Item(k * 10)]
            items += more
    items.extend(last)
    print(items)


if __name__ == "__main__":
    main()
