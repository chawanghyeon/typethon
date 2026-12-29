from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Base(BaseModel):
    name: str


class Child(Base):
    age: int


class Page(BaseModel, Generic[T]):
    items: list[T]


def read(raw: bytes) -> Base:
    return Base.model_validate_json(raw)


def main() -> None:
    print(Child.model_validate_json(b'{"name": "a", "age": 3}'), read(b'{"name": "a"}'))
    print(Page[int].model_validate_json(b'{"items": [1, "2"]}'), Page[int].model_validate_json('{"items": []}'))


if __name__ == "__main__":
    main()
