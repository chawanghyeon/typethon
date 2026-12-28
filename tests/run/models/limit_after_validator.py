from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, StringConstraints, ValidationError

from typethon import own


def double(value: int) -> int:
    return value * 2


def halve(value: int) -> int:
    return value // 2


def trimmed(value: str) -> str:
    return value.strip()


def doubled(value: list[int]) -> list[int]:
    return value + value


class Doubled(BaseModel):
    size: Annotated[int, AfterValidator(double), Field(le=10)]


class Halved(BaseModel):
    size: Annotated[int, AfterValidator(halve), Field(le=10, multiple_of=2)]


class LimitFirst(BaseModel):
    size: Annotated[int, Field(le=10), AfterValidator(double)]


class Between(BaseModel):
    size: Annotated[int, Field(le=10), AfterValidator(double), Field(ge=4), AfterValidator(halve)] = 3


class Name(BaseModel):
    name: Annotated[str, AfterValidator(trimmed), StringConstraints(min_length=2, pattern="^[a-z ]+$")]
    code: Annotated[str, BeforeValidator(trimmed), Field(max_length=3)] = "-"
    parts: Annotated[list[int], AfterValidator(doubled), Field(max_length=4)] = [1]


class Plain(Doubled):
    size: int


def built(size: int) -> None:
    try:
        print(Doubled(size=size))
    except ValidationError as e:
        print(e)
    try:
        print(Halved(size=size))
    except ValidationError as e:
        print(e)
    try:
        print(LimitFirst(size=size))
    except ValidationError as e:
        print(e)
    try:
        print(Between(size=size), Plain(size=size))
    except ValidationError as e:
        print(e)


def read(text: str) -> None:
    try:
        print(Doubled.model_validate_json(text))
    except ValidationError as e:
        print(e)
    try:
        print(Halved.model_validate_json(text))
    except ValidationError as e:
        print(e)
    try:
        print(LimitFirst.model_validate_json(text))
    except ValidationError as e:
        print(e)
    try:
        print(Between.model_validate_json(text), Plain.model_validate_json(text))
    except ValidationError as e:
        print(e)


def names(name: str, code: str, parts: own[list[int]]) -> None:
    try:
        print(Name(name=name, code=code, parts=parts))
    except ValidationError as e:
        print(e)


def main() -> None:
    for size in [1, 4, 6, 16, 40]:
        built(size)
        read(f'{{"size": {size}}}')
    names(" ab ", " abc ", [1, 2])
    names(" a ", " abcd ", [1, 2, 3])
    names(" AB ", "", [])
    texts = [
        '{"name": " ab ", "parts": [1, 2]}',
        '{"name": " a ", "code": " abcd ", "parts": [1, 2, 3]}',
        '{"name": " AB "}',
    ]
    for text in texts:
        try:
            print(Name.model_validate_json(text))
        except ValidationError as e:
            print(e)


if __name__ == "__main__":
    main()
