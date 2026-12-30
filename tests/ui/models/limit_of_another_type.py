from datetime import date, timedelta
from decimal import Decimal

from pydantic import BaseModel, Field


class Slot(BaseModel):
    length: timedelta = Field(gt=0)


class Day(BaseModel):
    day: date = Field(ge=timedelta(days=1))


class Room(BaseModel):
    seats: int = Field(gt=Decimal(1))


class Break(BaseModel):
    pause: timedelta = Field(multiple_of=timedelta(minutes=5))


class Later(BaseModel):
    day: date = Field(ge=date.today())


def main() -> None:
    print(Slot(length=timedelta(1)).length)


if __name__ == "__main__":
    main()
