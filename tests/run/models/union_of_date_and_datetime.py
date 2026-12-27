from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, TypeAdapter, ValidationError


class DayFirst(BaseModel):
    at: date | datetime


class MomentFirst(BaseModel):
    at: datetime | date


class Mixed(BaseModel):
    value: UUID | Decimal | timedelta


class NumberFirst(BaseModel):
    value: int | list[int]


class ListFirst(BaseModel):
    value: list[int] | int


DAYS = TypeAdapter(list[date | datetime])
MOMENTS = TypeAdapter(list[datetime | date])


def day_first(value: str) -> str:
    try:
        return repr(DayFirst.model_validate_json('{"at": ' + value + "}"))
    except ValidationError as e:
        return str(e)


def moment_first(value: str) -> str:
    try:
        return repr(MomentFirst.model_validate_json('{"at": ' + value + "}"))
    except ValidationError as e:
        return str(e)


def main() -> None:
    for value in ('"2020-01-01"', '"2020-01-01T00:00:00"', '"2020-01-01T05:00:00"', '"no"', "true"):
        print(value, day_first(value))
        print(value, moment_first(value))
    print(day_first("86400"))
    print(DAYS.validate_json('["2020-01-01"]'), MOMENTS.validate_json('["2020-01-01T00:00:00"]'))
    try:
        print(Mixed.model_validate_json('{"value": "no"}'))
    except ValidationError as e:
        print(e)
    try:
        print(NumberFirst.model_validate_json('{"value": null}'))
    except ValidationError as e:
        print(e)
    try:
        print(ListFirst.model_validate_json('{"value": null}'))
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
