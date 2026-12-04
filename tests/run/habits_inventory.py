from __future__ import annotations

import copy
from dataclasses import dataclass

from typethon import inout


@dataclass
class Item:
    name: str
    category: str
    price: float
    qty: int


def by_category(items: list[Item]) -> dict[str, list[Item]]:
    groups: dict[str, list[Item]] = {}
    for item in items:
        if item.category not in groups:
            groups[item.category] = []
        groups[item.category].append(copy.deepcopy(item))
    return groups


def total(items: list[Item]) -> float:
    s = 0.0
    for i in items:
        s += i.price * i.qty
    return s


def restock(items: inout[list[Item]], name: str, qty: int) -> None:
    for item in items:
        if item.name == name:
            item.qty += qty


def main() -> None:
    items = [
        Item("apple", "fruit", 0.5, 10),
        Item("pear", "fruit", 0.75, 4),
        Item("soap", "home", 2.0, 3),
    ]
    restock(items, "pear", 6)
    groups = by_category(items)
    for cat in sorted(groups):
        names = ", ".join(str(i.name) for i in groups[cat])
        print(f"{cat}: {names} total={total(groups[cat]):.2f}")
    cheap = sum(1 for i in items if i.price < 1.0)
    priciest = items[0]
    for i in items:
        if i.price > priciest.price:
            priciest = i
    print(cheap, priciest.name)


if __name__ == "__main__":
    main()
