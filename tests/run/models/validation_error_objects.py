from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, EmailStr, Field, TypeAdapter, ValidationError, field_validator, model_validator


class Item(BaseModel):
    name: str = Field(min_length=2)
    price: float = Field(gt=0)
    tags: list[str] = Field(default_factory=list, max_length=2)


class Order(BaseModel):
    number: int = Field(ge=1, alias="no")
    items: list[Item]
    total: Decimal = Field(default=Decimal(1), gt=0, max_digits=4, decimal_places=2)
    code: str = Field(default="A1", pattern="^[A-Z][0-9]$")


class Mail(BaseModel):
    to: list[EmailStr]


class Span(BaseModel):
    first: date
    last: date
    label: str = "x"

    @field_validator("label")
    @classmethod
    def lower(cls, value: str) -> str:
        assert value == value.lower(), "label is lower case"
        return value

    @model_validator(mode="after")
    def ordered(self) -> "Span":
        if self.last < self.first:
            raise ValueError("last is before first")
        return self


Numbers = TypeAdapter(list[int])


def show(error: ValidationError) -> None:
    print(error.title, error.error_count())
    for detail in error.errors():
        path = ""
        for part in detail["loc"]:
            if isinstance(part, int):
                path += f"[{part}]"
            else:
                path += f".{part}" if path else str(part)
        print(path, detail["type"], detail["msg"], detail.get("ctx"), detail.get("url"))
    print(error.errors())
    print(error.errors(include_url=False, include_context=False, include_input=False))
    print(str(error))


def messages(error: ValidationError) -> list[dict[str, Any]]:
    return error.errors(include_url=False)  # type: ignore


def read(text: str) -> None:
    try:
        print(Order.model_validate_json(text))
    except ValidationError as error:
        show(error)
        print(error.json())
        print(error.json(indent=2, include_url=False))


def main() -> None:
    read('{"no": 0, "items": [{"name": "a", "price": -1}, {"name": "ok", "price": "x", "tags": ["1", "2", "3"]}]}')
    read('{"no": 1, "items": [], "total": -1, "code": "it\'s \\"b\\""}')
    read("{")
    try:
        Item(name="\n'\"é\x7f", price=-0.5, tags=["a", "b", "c"])
    except ValidationError as error:
        show(error)
        print(error.json())
    try:
        Order(no=1, items=[], total=Decimal(-1))
    except ValidationError as error:
        print([detail["msg"] for detail in messages(error)], messages(error)[0]["ctx"])
        print(error.json(include_input=False))
    try:
        Mail(to=["a@example.com", "b"])
    except ValidationError as error:
        show(error)
    try:
        Span(first=date(2024, 1, 2), last=date(2024, 1, 1))
    except ValidationError as error:
        detail = error.errors()[0]
        print(detail["ctx"]["error"], detail["type"], error.errors(include_url=False))
    try:
        Span(first=date(2024, 1, 2), last=date(2024, 1, 3), label="Up")
    except ValidationError as error:
        show(error)
        print(error.json())
    try:
        Span.model_validate_json('{"first": "2024-01-02", "last": "2024-01-01", "label": "a"}')
    except ValidationError as error:
        show(error)
        print(error.json())
    try:
        Numbers.validate_json('[1, "x", null]')
    except ValidationError as error:
        show(error)


if __name__ == "__main__":
    main()
