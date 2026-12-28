from typing import Any

from pydantic import BaseModel, ValidationError, ValidationInfo, field_validator


class Clean(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def trimmed(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("*")
    @classmethod
    def filled(cls, value: str, info: ValidationInfo) -> str:
        if value == "":
            raise ValueError(f"{info.field_name} is empty")
        return value


class Named(Clean):
    first: str


class Full(Named):
    last: str
    title: str = " none "


class Loose(Full):
    nick: str

    @field_validator("*")
    @classmethod
    def filled(cls, value: str, info: ValidationInfo) -> str:
        return value or f"no {info.field_name}"


def build(first: str, last: str) -> str:
    try:
        return repr(Full(first=first, last=last))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(repr(Named(first=" ann ")))
    print(build(" ann ", " lee "))
    print(build("", " "))
    print(repr(Full.model_validate_json('{"first": " a ", "last": " b ", "title": " c "}')))
    print(repr(Loose(first="", last=" x ", nick=" ")))


if __name__ == "__main__":
    main()
