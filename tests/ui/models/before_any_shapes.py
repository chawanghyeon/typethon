from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, field_validator, model_validator
from pydantic.dataclasses import dataclass


def trimmed(value: str) -> str:
    return value.strip()


def whole(value: object) -> int:
    return 1 if value else 0


class Objects(BaseModel):
    name: str

    @field_validator("name", mode="before")
    @classmethod
    def same(cls, value: object) -> Any:
        return "x"


class Function(BaseModel):
    size: Annotated[int, BeforeValidator(whole)]


class Outside(BaseModel):
    name: str

    @field_validator("name", mode="before")
    @classmethod
    def raw(cls, value: Any) -> Any:
        return value

    @field_validator("name", mode="before")
    @classmethod
    def typed(cls, value: str) -> str:
        return value.strip()


class Unwritten(BaseModel):
    name: str

    @model_validator(mode="before")
    @classmethod
    def data(cls, data) -> Any:  # noqa: ANN001
        return {"name": "x"}


class Typed(BaseModel):
    name: str

    @model_validator(mode="before")
    @classmethod
    def data(cls, data: dict[str, str]) -> dict[str, str]:
        return data


class Wrapped(BaseModel):
    name: str

    @model_validator(mode="wrap")
    @classmethod
    def data(cls, data: Any, handler: Any) -> Any:
        return handler(data)


@dataclass
class Point:
    x: int

    @model_validator(mode="before")
    @classmethod
    def data(cls, data: Any) -> Any:
        return data


def main() -> None:
    print(Objects(name="a"), Function(size=1), Outside(name="b"), Unwritten(name="c"), Typed(name="d"))
    print(Wrapped(name="e"), Point(x=1))


if __name__ == "__main__":
    main()
