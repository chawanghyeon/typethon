from dataclasses import dataclass

from typethon import borrow


@dataclass
class Item:
    name: str
    price: float


def best(rows: list[Item]) -> borrow[Item]:
    top = rows[0]
    for row in rows:
        if row.price > top.price:
            top = row
    return top


def main() -> None:
    rows = [Item("a", 1.0), Item("b", 5.0)]
    print(best(rows).name)
    best(rows).name = "best"
    print(rows)


if __name__ == "__main__":
    main()
