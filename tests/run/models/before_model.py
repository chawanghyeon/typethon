from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from typethon import inout


class Person(BaseModel):
    first: str
    last: str
    age: int = 0

    @model_validator(mode="before")
    @classmethod
    def split_name(cls, data: Any) -> Any:
        if isinstance(data, str):
            parts = data.split(" ")
            return {"first": parts[0], "last": parts[-1]}
        return data


class Renamed(BaseModel):
    size: int = Field(ge=1)
    label: str = "none"

    @model_validator(mode="before")
    @classmethod
    def old_key(cls, data: inout[dict[str, Any]]) -> dict[str, Any]:
        if "width" in data:
            data["size"] = data.pop("width")
        return data

    @model_validator(mode="before")
    @classmethod
    def refuse(cls, data: dict[str, Any]) -> dict[str, Any]:
        if "secret" in data:
            raise ValueError("secret is not taken")
        assert "label" not in data or data["label"] != "bad", "bad label"
        return data

    @field_validator("label", mode="before")
    @classmethod
    def text(cls, value: Any) -> Any:
        return str(value)

    @model_validator(mode="after")
    def together(self) -> "Renamed":
        if self.size == 13:
            raise ValueError("thirteen")
        return self


class Wider(Renamed):
    depth: int = 1


class Group(BaseModel):
    owner: Person
    members: list[Person] = []


def renamed(text: str) -> None:
    try:
        print(repr(Renamed.model_validate_json(text)))
    except ValidationError as e:
        print(e)
    try:
        print(repr(Wider.model_validate_json(text)))
    except ValidationError as e:
        print(e)


def main() -> None:
    print(repr(Person.model_validate("Ada Lovelace")))
    print(repr(Person(first="Ada", last="L", age="36")))
    print(repr(Group.model_validate({"owner": "Ada L", "members": ["Bo B", {"first": "C", "last": "D"}]})))
    try:
        print(repr(Group.model_validate({"owner": "Ada L", "members": [{"first": "C"}, 4]})))
    except ValidationError as e:
        print(e)
    renamed('{"width": 3}')
    renamed('{"size": 2, "label": 5}')
    renamed('{"width": 0}')
    renamed('{"width": 13}')
    renamed('{"secret": 1}')
    renamed('{"size": 1, "label": "bad"}')
    print(repr(Renamed(size="4", label=2)))
    try:
        print(repr(Renamed(size=13)))
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
