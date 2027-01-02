from dataclasses import dataclass
from decimal import Decimal


@dataclass
class Line:
    name: str
    price: Decimal


def taxed(price: Decimal, rate: Decimal = Decimal("0.1")) -> Decimal:
    return price + price * rate


def total(lines: list[Line]) -> Decimal:
    return sum([line.price for line in lines], Decimal(0))


def kind(value: Decimal | int | str | None) -> str:
    return "decimal" if isinstance(value, Decimal) else "other"


def parts(value: Decimal) -> tuple[Decimal, dict[str, Decimal]]:
    return -value, {"half": value / 2}


def over(value: Decimal) -> Decimal:
    return value / 0
