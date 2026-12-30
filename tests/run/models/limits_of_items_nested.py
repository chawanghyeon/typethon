from __future__ import annotations

from dataclasses import astuple, dataclass, field
from datetime import date
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
)

Code = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Z]{2}\d+$")]
Raw = Annotated[str, StringConstraints(pattern=r"^[a-z]{2}\d+$")]
Tag = Annotated[str, StringConstraints(min_length=2, max_length=6)]
Percent = Annotated[float, Field(ge=0, le=100)]


class Line(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    counts: list[PositiveInt] = Field(min_length=1, max_length=3)
    shares: dict[Tag, Percent] = {}
    pair: tuple[NonNegativeInt, Tag] = (0, "none")
    kinds: set[Literal["a", "b"]] = set()
    maybe: list[Annotated[int, Field(multiple_of=5)] | None] = []


class Order(BaseModel):
    lines: list[Line]
    due: date | None = None
    grid: list[list[Annotated[int, Field(lt=10)]]] = [[1]]

    @field_validator("lines")
    @classmethod
    def some(cls, value: list[Line]) -> list[Line]:
        if len(value) > 2:
            raise ValueError("too many lines")
        return value


@dataclass
class Point:
    x: int
    y: float


@dataclass
class Shape:
    name: str
    points: list[Point]
    index: dict[str, Point] = field(default_factory=dict)
    size: tuple[int, int] = (1, 2)
    origin: Point | None = None


Codes = TypeAdapter(list[Raw])
Grid = TypeAdapter(dict[str, list[PositiveInt]])


def tried(text: str) -> None:
    try:
        order = Order.model_validate_json(text)
        print(order)
        print(order.model_dump_json())
    except ValidationError as e:
        print(e.error_count(), e)
        for err in e.errors():
            print(err["loc"], err["type"], err["msg"])


def main() -> None:
    tried('{"lines": [{"code": " ab12 ", "counts": [1, "2"], "shares": {"RED": 5}, "kinds": ["a", "a"]}]}')
    tried(
        '{"lines": [{"code": "a1", "counts": [0, -1, 3, 4], "shares": {"R": 5, "blue": 101}, "pair": [-1, "toolong"]}]}'
    )
    tried(
        '{"lines": [{"code": "ab1", "counts": [], "kinds": ["c"], "maybe": [5, 7, null], "x": 1}], "due": "2024-13-01"}'
    )
    tried('{"lines": [], "grid": [[1, 10], [], [9, "x"]]}')
    tried('{"lines": [{"code": "ab1", "counts": [1]}, {"code": "ab1", "counts": [1]}, {"code": "ab1", "counts": [1]}]}')
    print(Codes.validate_json('["xy1", "zz22"]'), Grid.validate_python({"a": [1, 2]}))
    for bad in ('["x"]', '{"a": 1}'):
        try:
            print(Codes.validate_json(bad))
        except ValidationError as e:
            print(e)
    try:
        Grid.validate_json('{"a": [1, 0], "b": [true, 1.5]}')
    except ValidationError as e:
        print(e)
    s = Shape("s", [Point(1, 2.0), Point(3, 4.5)], {"a": Point(0, 0.0)}, origin=Point(9, 9.0))
    print(astuple(s))
    print(astuple(Shape("t", [])))


if __name__ == "__main__":
    main()
