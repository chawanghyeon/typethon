from dataclasses import dataclass


@dataclass
class Item:
    n: int


def read(k: int) -> list[Item]:
    return [Item(k), Item(k + 1)]


def main() -> None:
    items = []
    table: dict[str, Item] = {}
    for k in range(2):
        found = read(k)
        print(len(found))
        items.extend(found)
        more = read(k + 5)
        items += more
        named = {f"n{k}": Item(k)}
        table.update(named)
    print(items, table)
    late = read(9)
    items[1:2] = late
    print(items)


if __name__ == "__main__":
    main()
