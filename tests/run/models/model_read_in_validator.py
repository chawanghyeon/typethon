from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, Field, ValidationError, field_validator, model_validator


class Point(BaseModel):
    x: int
    y: int = Field(ge=0)

    @field_validator("x")
    @classmethod
    def small(cls, value: int) -> int:
        if value > 9:
            raise ValueError("first line\nsecond line")
        return value


def pointed(value: str) -> str:
    point = Point.model_validate_json(value)
    return f"{point.x},{point.y}"


class Shape(BaseModel):
    name: str
    corner: str
    middle: Annotated[str, AfterValidator(pointed)] = '{"x": 0, "y": 0}'

    @field_validator("corner")
    @classmethod
    def reads(cls, value: str) -> str:
        return pointed(value)


class Range(BaseModel):
    start: int
    size: int

    @model_validator(mode="after")
    def fits(self) -> Self:
        if self.size == 0:
            raise ValueError("nothing in it")
        point = Point(x=self.start, y=self.start + self.size)
        if point.x == 0:
            raise ValueError("starts at zero")
        return self


class Plan(BaseModel):
    ranges: list[Range]


def build(corner: str, middle: str) -> str:
    try:
        return repr(Shape(name="s", corner=corner, middle=middle))
    except ValidationError as e:
        return str(e)


def read(text: str) -> str:
    try:
        return repr(Shape.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def ranged(start: int, size: int) -> str:
    try:
        return repr(Range(start=start, size=size))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(build('{"x": 1, "y": 2}', '{"x": 3, "y": 4}'))
    print(build('{"x": "q", "y": -1}', '{"y": 1}'))
    print(build('{"x": 10, "y": 1}', "{"))
    print(read('{"name": 5, "corner": "{\\"x\\": 1, \\"y\\": -4}"}'))
    print(ranged(1, 2))
    print(ranged(1, 0))
    print(ranged(20, -30))
    try:
        Plan.model_validate_json('{"ranges": [{"start": 1, "size": 1}, {"start": 9, "size": -10}]}')
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
