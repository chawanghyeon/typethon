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
        names: list[str] = []
        for i in groups[cat]:
            names.append(str(i.name))
        print(cat + ":", ", ".join(names), "total=" + str(total(groups[cat])))
    cheap = 0
    priciest = 0
    for k, i in enumerate(items):
        if i.price < 1.0:
            cheap += 1
        if i.price > items[priciest].price:
            priciest = k
    print(cheap, items[priciest].name)


if __name__ == "__main__":
    main()
