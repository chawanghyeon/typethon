from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, ValidationError, field_validator


def day_of(value: Any) -> date:
    if isinstance(value, str) and len(value) == 8:
        return date(int(value[:4]), int(value[4:6]), int(value[6:]))
    raise ValueError("a day is YYYYMMDD")


class Event(BaseModel):
    day: Annotated[date, BeforeValidator(day_of)]
    until: Annotated[date | None, BeforeValidator(lambda v: date(int(v[:4]), 1, 1) if isinstance(v, str) else v)] = None
    price: Decimal = Decimal("1.50")
    sizes: set[int] = set()

    @field_validator("price", mode="before")
    @classmethod
    def cents(cls, value: Any) -> Decimal:
        if isinstance(value, int):
            return Decimal(value) / 100
        raise ValueError("a price is a whole number of cents")

    @field_validator("sizes", mode="before")
    @classmethod
    def split(cls, value: Any) -> set[int]:
        if isinstance(value, str):
            return {int(part) for part in value.split()}
        return set()


class Shelf(BaseModel):
    model_config = ConfigDict(validate_assignment=True)
    count: int = 0

    @field_validator("count", mode="before")
    @classmethod
    def at_most_five(cls, value: Any) -> Any:
        if isinstance(value, int) and value > 5:
            return 5
        return value


class Started(BaseModel):
    model_config = ConfigDict(validate_default=True)
    day: date = date(2026, 1, 2)
    price: Decimal | None = None

    @field_validator("day", "price", mode="before")
    @classmethod
    def same(cls, value: Any) -> Any:
        return value


def shown(text: str) -> None:
    try:
        print(repr(Event.model_validate_json(text)))
    except ValidationError as e:
        print(e)


def main() -> None:
    print(repr(Event(day="20260102", price=250, sizes="3 1")))
    print(repr(Event(day="20260102", until="2027-05-01")))
    shown('{"day": "20261224", "until": "2028", "price": 1999, "sizes": "7"}')
    shown('{"day": "2026", "price": "1"}')
    try:
        print(repr(Event(day="tomorrow", price="1")))
    except ValidationError as e:
        print(e)
    shelf = Shelf(count=9)
    print(shelf)
    shelf.count = 3
    print(shelf)
    shelf.count = 7
    print(shelf)
    print(repr(Started()))
    print(repr(Started.model_validate({})))
    print(repr(Started(day="2026-03-04", price="2.5")))


if __name__ == "__main__":
    main()
