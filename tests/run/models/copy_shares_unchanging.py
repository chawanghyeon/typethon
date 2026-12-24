from datetime import date, timedelta
from decimal import Decimal
from enum import Enum
from uuid import UUID

from pydantic import BaseModel


class Color(Enum):
    RED = "red"
    BLUE = "blue"


class Parcel(BaseModel):
    name: str
    color: Color
    sent: date
    price: Decimal
    key: UUID
    wait: timedelta | None = None
    seal: bytes = b"wax"


def main() -> None:
    key = UUID("12345678-1234-5678-1234-567812345678")
    first = Parcel(name="a", color=Color.RED, sent=date(2026, 1, 2), price=Decimal("1.50"), key=key)
    second = first.model_copy()
    print(second == first, second.color, second.sent, second.wait, second.seal, second.price, second.key)
    print(first.name)


if __name__ == "__main__":
    main()
