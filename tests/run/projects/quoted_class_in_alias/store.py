from dataclasses import dataclass
from typing import TypeAlias

Rows = dict[str, "Item"]
Pairs = list[tuple[int, "Item"]]


@dataclass
class Item:
    name: str
    size: int


def rows(name: str) -> Rows:
    return {name: Item(name, len(name))}


def pairs(names: list[str]) -> Pairs:
    return [(k, Item(name, k)) for k, name in enumerate(names)]


Maybe: TypeAlias = "Item | None"
LEVELS = {"Item": 3}
LEVEL = LEVELS["Item"]


def last(size: int) -> Maybe:
    return Item("last", size) if size else None
