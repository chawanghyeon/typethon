from dataclasses import dataclass
from decimal import Decimal

PRICES = {"base": Decimal("0.5")}


@dataclass
class Row:
    name: str
    price: Decimal = PRICES["base"]


def row(name: str) -> Row:
    return Row(name)
