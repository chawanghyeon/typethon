from typing import Annotated, Any, Generic, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    ValidationError,
    conlist,
    field_validator,
    model_validator,
)
from pydantic.dataclasses import dataclass

T = TypeVar("T")
Small = Annotated[int, Field(ge=0, le=9)]


class Page(BaseModel, Generic[T]):
    items: list[T]
    marks: list[Small] = []


class Lines(BaseModel):
    model_config = ConfigDict(frozen=True)
    cells: conlist(conlist(PositiveInt), min_length=1) = [[1]]  # type: ignore
    extra: dict[str, list[Small]] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def filled(cls, data: Any) -> Any:  # noqa: ANN401
        if isinstance(data, dict) and "row" in data:
            given = dict(data)
            given["cells"] = [given.pop("row")]
            return given
        return data


class Child(Lines):
    more: tuple[Small, ...] = ()

    @field_validator("more", mode="before")
    @classmethod
    def one(cls, value: Any) -> Any:  # noqa: ANN401
        return [value] if isinstance(value, int) else value


@dataclass
class Point:
    at: list[Small]


def shown(data: Any) -> None:  # noqa: ANN401
    try:
        print(Child.model_validate(data))
    except ValidationError as e:
        print(e)


def main() -> None:
    print(Page[str](items=["a"], marks=[1, 2]))
    try:
        Page[int](items=[1], marks=[1, 10])
    except ValidationError as e:
        print(e)
    shown({"row": [1, 2], "more": 3})
    shown({"row": [1, 0], "more": 30, "extra": {"a": [1, -1]}})
    shown({"cells": [], "more": [1, "2", "x"]})
    kept = Child(cells=[[1, 2], [3]], more=(1, 2))
    print(kept.model_copy(update={"more": (5,)}, deep=True), kept.model_dump(mode="json"))
    try:
        Child(cells=[[1, 2], [3, -3]], more=(1, 20), extra={"b": [], "c": [11]})
    except ValidationError as e:
        print(e)
    try:
        print(Point([1, 2]), Point(at=[1, 12]))
    except ValidationError as e:
        print(e)
    print(Page[int].model_construct(items=[1], marks=[100]))


if __name__ == "__main__":
    main()
