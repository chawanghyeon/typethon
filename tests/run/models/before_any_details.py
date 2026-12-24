from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class Line(BaseModel):
    kind: Literal["in", "out"]
    amount: Decimal


class Entry(BaseModel):
    day: date
    lines: list[Line]
    count: int = Field(ge=1)

    @field_validator("day", "lines", "count", mode="before")
    @classmethod
    def present(cls, value: Any) -> Any:
        if value == "":
            raise ValueError("is empty")
        if isinstance(value, list) and len(value) == 0:
            raise AssertionError("has no lines")
        return value


class Setting(BaseModel):
    model_config = ConfigDict(validate_assignment=True)
    level: int

    @field_validator("level", mode="before")
    @classmethod
    def small(cls, value: Any) -> Any:
        if value == 9:
            raise ValueError("nine")
        return value


def show(error: ValidationError) -> None:
    print(error.error_count(), error.title)
    print(error)
    for found in error.errors(include_url=False, include_context=False):
        print(found["type"], found["loc"], found["msg"], found["input"])


def read(text: str) -> None:
    try:
        print(repr(Entry.model_validate_json(text)))
    except ValidationError as e:
        show(e)


def main() -> None:
    read('{"day": "2026-01-02", "lines": [{"kind": "in", "amount": "1.50"}], "count": "2"}')
    read('{"day": "", "lines": [], "count": 0}')
    read('{"day": "2026-13-02", "lines": [{"kind": "up", "amount": "x"}, 3], "count": "two"}')
    lines: list[dict[str, Any]] = [{"kind": "out", "amount": 2}]
    print(repr(Entry(day="2026-01-02", lines=lines, count=2)))
    try:
        print(repr(Entry(day="", lines=[{"kind": "up", "amount": "x"}, 3], count=0)))
    except ValidationError as e:
        show(e)
    setting = Setting(level="3")
    setting.level = 4
    print(setting)
    try:
        setting.level = 9
    except ValidationError as e:
        show(e)
    print(setting)


if __name__ == "__main__":
    main()
