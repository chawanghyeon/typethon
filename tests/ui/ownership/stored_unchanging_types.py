from datetime import date
from decimal import Decimal
from enum import Enum
from uuid import UUID


class Color(Enum):
    RED = "red"
    BLUE = "blue"


class Parcel:
    def __init__(self, color, sent, seal, key, price, marks) -> None:
        self.color = color
        self.sent = sent
        self.seal = seal
        self.key = key
        self.price = price
        self.marks = marks


def main() -> None:
    color, sent, key = Color.BLUE, date(2026, 1, 2), UUID("12345678-1234-5678-1234-567812345678")
    parcel = Parcel(color, sent, b"wax", key, Decimal("1.50"), ["a"])
    print(parcel.color, parcel.sent, parcel.seal, parcel.key, parcel.price, parcel.marks)
    print(color, sent, key)


if __name__ == "__main__":
    main()
