from datetime import date, timedelta
from decimal import Decimal
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class Color(Enum):
    RED = "red"


class Cat(BaseModel):
    kind: Literal["cat"]


class Dog(BaseModel):
    kind: Literal["dog"]


class Order(BaseModel):
    day: date | None = None
    price: Decimal | None = None
    color: Color | None = None
    wait: timedelta | None = None
    tags: set[str] | None = None
    cat: Cat | None = None

    @field_validator("*", mode="before")
    @classmethod
    def same(cls, value: Any) -> Any:
        return value


class Owner(BaseModel):
    pet: Cat | Dog = Field(discriminator="kind")

    @field_validator("pet", mode="before")
    @classmethod
    def same(cls, value: Any) -> Any:
        return value


def main() -> None:
    price = Decimal("1.5")
    print(Order(day=date(2026, 1, 2)))
    print(Order(price=price + 1))
    print(Order(color=Color.RED))
    print(Order(wait=timedelta(seconds=2)))
    print(Order(tags={"a"}))
    print(Order(cat=Cat(kind="cat")))
    print(Owner(pet={"kind": "cat"}))
    print(Order.model_construct(day=None))


if __name__ == "__main__":
    main()
