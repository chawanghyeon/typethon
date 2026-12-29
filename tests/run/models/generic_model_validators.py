import copy
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, field_validator, model_validator

T = TypeVar("T")


class Section(BaseModel, Generic[T]):
    name: str
    items: list[T]
    note: str = ""

    @model_validator(mode="before")
    @classmethod
    def wrapped(cls, data: Any) -> Any:  # noqa: ANN401
        if isinstance(data, list):
            return {"name": "bare", "items": copy.deepcopy(data)}
        return data

    @field_validator("note", mode="before")
    @classmethod
    def noted(cls, value: Any) -> Any:  # noqa: ANN401
        return str(value)


class Page(BaseModel):
    a: Section[int]
    b: Section[str]


def main() -> None:
    print(Page.model_validate_json('{"a": [1, 2], "b": {"name": "x", "items": ["y"], "note": 5}}'))


if __name__ == "__main__":
    main()
