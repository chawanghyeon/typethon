from dataclasses import dataclass


@dataclass
class Item:
    n: int


def read(k: int) -> list[Item]:
    return [Item(k), Item(k + 1)]


def main() -> None:
    items: list[Item] = []
    found = read(3)
    items.extend(found)
    print(len(found))
    extra = read(8)
    for _ in range(2):
        items += extra
    items.extend(items)
    print(items)


if __name__ == "__main__":
    main()
