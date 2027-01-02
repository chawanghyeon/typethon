import pprint
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any, TypedDict


class Side(Enum):
    LEFT = "left"
    RIGHT = "right"


@dataclass
class Node:
    name: str
    after: "Node | None" = None
    sizes: dict[Side, list[int]] = field(default_factory=dict)


@dataclass
class Base:
    name: str


@dataclass
class Long(Base):
    text: str


class Row(TypedDict):
    name: str
    sizes: list[int]


def main() -> None:
    chain = Node("first " * 4, Node("second " * 4, Node("third")), {Side.RIGHT: list(range(9))})
    pprint.pprint(chain, width=40)
    pprint.pprint({date(2024, 5, 6): "x" * 20, date(2023, 1, 2): "y" * 20}, width=30)
    pprint.pprint([Decimal("1.50"), Decimal("2")], width=12)
    pprint.pprint({Path("b"): 1, Path("a"): 2}, width=12)
    row: Row = {"name": "n" * 20, "sizes": [1, 2, 3]}
    pprint.pprint(row, width=20)
    mixed: dict[int | str, float] = {"b": 1.5, 10: 2.5, "a": 3.5, 9: 4.5}
    pprint.pprint(mixed, width=10)
    data: dict[str, Any] = {"when": None, "parts": [{"z": 1, "a": "text " * 8}, [], {}]}
    pprint.pprint(data, width=30)
    pprint.pprint(bytearray(b"0123456789abcdef"), width=24)
    print(pprint.pformat([True, None, 1e30, float("inf")], width=5))
    shown: list[Base] = [Base("a"), Long("b", "c")]
    pprint.pprint(shown)


if __name__ == "__main__":
    main()
