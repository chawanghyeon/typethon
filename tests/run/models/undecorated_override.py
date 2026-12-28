from typing import Any

from pydantic import BaseModel, ValidationError, computed_field, field_serializer, field_validator, model_validator


class Box(BaseModel):
    side: int
    cents: int = 5

    @computed_field
    @property
    def area(self) -> int:
        return self.side * self.side

    @field_validator("side")
    @classmethod
    def check(cls, value: int) -> int:
        if value < 1:
            raise ValueError("no side")
        return value

    @field_serializer("cents")
    def shown(self, value: int) -> str:
        return f"{value}c"

    @model_validator(mode="after")
    def fits(self) -> "Box":
        if self.side > 50:
            raise ValueError("too large")
        return self


class Lid(Box):
    @property
    def area(self) -> int:
        return self.side

    @classmethod
    def check(cls, value: int) -> int:
        if value < 20:
            raise ValueError("too small for a lid")
        return value + 100

    def shown(self, value: int) -> str:
        return f"EUR {value}"

    def fits(self) -> "Box":
        if self.side > 140:
            raise ValueError("too large for a lid")
        return self


class Cover(Lid):
    @property
    def area(self) -> int:
        return -self.side


class Shelf(BaseModel):
    width: int

    @computed_field(alias="shelfSize")
    @property
    def size(self) -> int:
        """How wide it is."""
        return self.width


class Drawer(Shelf):
    @property
    def size(self) -> int:
        """Twice as wide."""
        return self.width * 2


class Total(BaseModel):
    first: int

    @model_validator(mode="before")
    @classmethod
    def named(cls, data: dict[str, Any]) -> dict[str, Any]:
        if "one" in data:
            return {"first": data["one"]}
        return data


class Sum(Total):
    @classmethod
    def named(cls, data: dict[str, Any]) -> dict[str, Any]:
        if "two" in data:
            return {"first": data["two"]}
        return data


def tried(text: str) -> str:
    try:
        return repr(Lid.model_validate_json(text))
    except ValidationError as error:
        return str(error)


def main() -> None:
    print(repr(Box(side=3)), Box(side=3).model_dump_json())
    lid = Lid(side=25)
    print(repr(lid), lid.model_dump())
    print(repr(Cover(side=30)), Cover(side=30).model_dump_json())
    print(tried('{"side": 40}'))
    print(tried('{"side": 5}'))
    print(tried('{"side": 45}'))
    print(Drawer.model_json_schema(mode="serialization"))
    print(repr(Drawer(width=4)), Drawer(width=4).model_dump_json(by_alias=True))
    print(Total.model_validate({"one": 1}), Sum.model_validate({"two": 2}))


if __name__ == "__main__":
    main()
