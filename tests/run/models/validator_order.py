from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ValidationError, field_validator


def add_a(value: str) -> str:
    return value + "a"


def add_b(value: str) -> str:
    return value + "b"


class Named(BaseModel):
    name: str
    code: Annotated[str, BeforeValidator(add_a), BeforeValidator(add_b)] = "-"

    @field_validator("name", mode="before")
    @classmethod
    def first(cls, v: str) -> str:
        return v + "1"

    @field_validator("name", mode="before")
    @classmethod
    def second(cls, v: str) -> str:
        return v + "2"

    @field_validator("name")
    @classmethod
    def third(cls, v: str) -> str:
        return v + "3"

    @field_validator("name")
    @classmethod
    def fourth(cls, v: str) -> str:
        if len(v) > 8:
            raise ValueError("too long: " + v)
        return v + "4"


def main() -> None:
    print(Named(name="x", code="c"))
    print(Named.model_validate_json('{"name": "x", "code": "c"}'))
    try:
        Named(name="longer", code="c")
    except ValidationError as e:
        print(e)
    try:
        Named.model_validate_json('{"name": "longer"}')
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
