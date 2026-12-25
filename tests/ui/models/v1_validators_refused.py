from typing import Any, Optional

from pydantic import BaseModel, root_validator, validator


class Country(BaseModel):
    name: str

    @validator("name", pre=True, always=True)
    def name_is_none(cls, v: Optional[str]) -> str:
        return v or "none"


class Tags(BaseModel):
    names: list[str]

    @validator("names", each_item=True)
    def lower(cls, v: str) -> str:
        return v.lower()


class Whole(BaseModel):
    first: int
    last: int

    @validator("last")
    def total(cls, v: int, values: dict[str, Any]) -> int:
        return v + len(values)


class Old(BaseModel):
    first: int

    @validator("first")
    def named(cls, v: int, field: Any) -> int:
        return v


class Late(BaseModel):
    first: int

    @root_validator
    def check(cls, values: dict[str, Any]) -> dict[str, Any]:
        return values


class Listed(BaseModel):
    first: int

    @root_validator(skip_on_failure=True)
    def check(cls, values: dict[str, Any]) -> dict[str, Any]:
        for name in values:
            print(name)
        return values


def main() -> None:
    pass


if __name__ == "__main__":
    main()
