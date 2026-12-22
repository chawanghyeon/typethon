from dataclasses import dataclass


@dataclass
class Item:
    name: str
    qty: int


def total(items: list[Item]) -> int:
    n = 0
    for item in items:
        n += item.qty
    return n
