from typing import Annotated, Literal, TypeAlias

from pydantic import AfterValidator, BaseModel, Field, PositiveInt, ValidationError

Money: TypeAlias = Annotated[int, Field(ge=0)]
Low: TypeAlias = Annotated[str, AfterValidator(lambda s: s.lower())]


class A(BaseModel):
    a: Low


class B(BaseModel):
    b: PositiveInt | None


class Cat(BaseModel):
    kind: Literal["cat"]
    lives: int


class Dog(BaseModel):
    kind: Literal["dog"]


Pet: TypeAlias = Annotated[Cat | Dog, Field(discriminator="kind")]


def plain(x: Low) -> Low:
    return x


class D(BaseModel):
    d: Money | None = None
    e: Low = "k"
    pet: Pet | None = None


class C(BaseModel):
    c: "Money"


def main() -> None:
    print(A.model_validate_json('{"a": "X"}'))
    for text in ('{"b": 0}',):
        try:
            print(B.model_validate_json(text))
        except ValidationError as e:
            print(e)
    try:
        print(C.model_validate_json('{"c": -1}'))
    except ValidationError as e:
        print(e)
    try:
        print(D.model_validate_json('{"d": -1, "e": "XY", "pet": {"kind": "cat"}}'))
    except ValidationError as e:
        print(e)
    print(D(d=3).e, plain("Q"), C.model_json_schema(), D.model_json_schema())


if __name__ == "__main__":
    main()
