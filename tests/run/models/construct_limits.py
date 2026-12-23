from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, conlist, conset, field_validator

from typethon import own


class Numbers(BaseModel):
    count: int = Field(gt=0, le=10, multiple_of=2)
    ratio: float = Field(ge=-0.5, lt=1)
    price: Decimal = Field(max_digits=4, decimal_places=2, gt=0)


class Sizes(BaseModel):
    names: conlist(str, min_length=1, max_length=2)  # type: ignore
    ids: conset(int, min_length=1, max_length=2)  # type: ignore
    table: dict[str, int] = Field(max_length=1)


class Note(BaseModel):
    text: str = Field(max_length=5)


class Pick(BaseModel):
    kind: Literal["cat", "dog"]
    key: int | str
    note: Note | None = None

    @field_validator("kind")
    @classmethod
    def no_dogs(cls, value: Literal["cat", "dog"]) -> Literal["cat", "dog"]:
        if value == "dog":
            raise ValueError("no dogs")
        return value

    @field_validator("key")
    @classmethod
    def filled(cls, value: int | str) -> int | str:
        if isinstance(value, str) and value == "":
            raise ValueError("empty text")
        if isinstance(value, int) and value == 0:
            raise ValueError("zero key")
        return value


def numbers(count: int, ratio: float, price: Decimal) -> str:
    try:
        return repr(Numbers(count=count, ratio=ratio, price=price))
    except ValidationError as e:
        return str(e)


def sizes(names: own[list[str]], ids: own[set[int]], table: own[dict[str, int]]) -> str:
    try:
        return repr(Sizes(names=names, ids=ids, table=table))
    except ValidationError as e:
        return str(e)


def pick(kind: Literal["cat", "dog"], key: int | str) -> str:
    try:
        return repr(Pick(kind=kind, key=key))
    except ValidationError as e:
        return str(e)


def note(text: str) -> str:
    try:
        return repr(Pick(kind="cat", key=1, note=Note(text=text)))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(numbers(4, -0.25, Decimal("12.50")))
    print(numbers(3, 1.0, Decimal("1.234")))
    print(numbers(12, -0.75, Decimal(-1)))
    print(numbers(0, 0.0, Decimal("123.4")))
    print(sizes(["a"], {1}, {"a": 1}))
    print(sizes([], set(), {"a": 1, "b": 2}))
    print(sizes(["a", "b", "c"], {1, 2, 3}, {}))
    print(pick("cat", 1))
    print(pick("dog", 0))
    print(pick("dog", ""))
    print(note("short"))
    print(note("longer"))
    print(note("\u00e9" * 24))
    print(note("\u00e9" * 25))
    print(note("a" + "\uac00" * 40 + "b"))


if __name__ == "__main__":
    main()
