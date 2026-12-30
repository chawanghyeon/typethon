from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, ValidationError

STEP = timedelta(minutes=15)
FIRST = date(2025, 1, 1)
QUARTER = Decimal("0.25")


class Slot(BaseModel):
    length: timedelta = Field(gt=timedelta(0), le=timedelta(hours=4))
    pause: timedelta | None = Field(default=None, ge=STEP)
    day: date = Field(ge=FIRST, lt=date(2026, 1, 1))
    hours: Decimal = Field(multiple_of=QUARTER, gt=Decimal("0.50"), max_digits=4)  # type: ignore
    price: Annotated[Decimal, Field(ge=1, lt=Decimal("1E+2"))] = Decimal(5)


def show(text: str) -> None:
    try:
        print(repr(Slot.model_validate_json(text)))
    except ValidationError as e:
        print(e)
        print(e.json(include_url=False))


def build(length: timedelta, day: date, hours: Decimal, price: Decimal, pause: timedelta | None) -> None:
    try:
        print(Slot(length=length, day=day, hours=hours, price=price, pause=pause))
    except ValidationError as e:
        print(e)
        for one in e.errors():
            print(one["type"], one["loc"], one["msg"])


def main() -> None:
    show('{"length": "PT1H", "day": "2025-06-01", "hours": "0.75"}')
    show('{"length": "PT0S", "pause": 60, "day": "2024-06-01", "hours": "0.3", "price": 0}')
    show('{"length": "PT5H", "pause": "PT15M", "day": "2026-01-01", "hours": 0.5, "price": 100}')
    build(timedelta(hours=1), date(2025, 3, 4), Decimal("1.25"), Decimal(2), None)
    build(timedelta(0), date(2024, 3, 4), Decimal("0.3"), Decimal(0), timedelta(minutes=1))
    build(timedelta(days=1, seconds=61), date(2027, 3, 4), Decimal("0.5"), Decimal(100), STEP)
    print(Slot.model_json_schema())


if __name__ == "__main__":
    main()
