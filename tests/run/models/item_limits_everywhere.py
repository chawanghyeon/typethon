import json
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    RootModel,
    TypeAdapter,
    ValidationError,
    field_validator,
)

MOST = 3
Tag = Annotated[str, Field(min_length=1, max_length=4)]


class Line(BaseModel):
    model_config = ConfigDict(validate_assignment=True)
    name: Tag
    amounts: Annotated[list[PositiveInt], Field(min_length=1, alias="how_many")]
    prices: dict[str, Annotated[float, Field(gt=0, allow_inf_nan=False)]] = {}
    tags: frozenset[Tag] = Field(default=frozenset(), max_length=2)
    limits: list[Annotated[int, Field(le=MOST)]] | None = None

    @field_validator("limits")
    @classmethod
    def ordered(cls, value: list[int] | None) -> list[int] | None:
        if value is not None and value != sorted(value):
            raise ValueError("not in order")
        return value


class Order(BaseModel):
    lines: list[Line]
    totals: tuple[NonNegativeInt, NonNegativeInt] = (0, 0)


class Scores(RootModel[dict[Tag, list[PositiveInt]]]):
    pass


ADAPTER = TypeAdapter(list[PositiveInt])


def tried(text: str) -> None:
    try:
        print(Order.model_validate_json(text))
    except ValidationError as e:
        print(e.error_count())
        for err in e.errors(include_url=False):
            print(err["loc"], err["type"], err["msg"], err["input"])


def main() -> None:
    tried('{"lines": [{"name": "abcde", "how_many": [1, 0], "prices": {"a": 0, "b": 1.5}, "limits": [4, 1]}]}')
    tried('{"lines": [{"name": "abc", "how_many": [], "tags": ["a", "b", "", "c"], "limits": [2, 1]}]}')
    tried('{"lines": [{"name": "abc", "how_many": [3], "tags": ["a", "b", "a"], "limits": [1, 3]}], "totals": [1, -1]}')
    try:
        Line(name="", how_many=[0, 1, -1], prices={"x": float("inf"), "y z": -1.0}, tags=frozenset({"abcde"}))
    except ValidationError as e:
        for err in e.errors(include_url=False):
            print(err["loc"], err["type"], err["msg"], err["ctx"] if "ctx" in err else None, err["input"])
    line = Line(name="n", how_many=[1])
    try:
        line.amounts = [5, 0]
    except ValidationError as e:
        print(e)
    print(line, line.amounts)
    for raw in ({"ab": [1, 2]}, {"abcde": [0]}, {"": [1]}):
        data: Any = raw
        try:
            print(Scores.model_validate(data))
        except ValidationError as e:
            print(e)
    try:
        print(ADAPTER.validate_json("[1, 2]"), ADAPTER.validate_json("[1, -2]"))
    except ValidationError as e:
        print(e)
    print(json.dumps(Order.model_json_schema(), indent=1))


if __name__ == "__main__":
    main()
