from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Cat(BaseModel):
    kind: Literal["cat"] = "cat"


class Dog(BaseModel):
    kind: Literal["dog"] = "dog"


class Owner(BaseModel):
    pet: Cat | Dog = Field(discriminator="kind")


class Person(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    full_name: str = Field(alias="fullName")


class Batch(BaseModel):
    items: list[int] = Field(default=[], max_length=2)
    ids: frozenset[int] | int = 0


class Price(BaseModel):
    amount: float = Field(multiple_of=0.1)


def owner(text: str) -> str:
    try:
        return repr(Owner.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def person(text: str) -> str:
    try:
        return repr(Person.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def batch(text: str) -> str:
    try:
        return repr(Batch.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def price(text: str) -> str:
    try:
        return repr(Price.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def priced(amount: float) -> str:
    try:
        return repr(Price(amount=amount))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(owner('{"pet": {"kind": "' + "é" * 600 + '"}}'))
    print(len(owner('{"pet": {"kind": "bi\\u0000rd"}}')))
    print(person('{"fullName": "a", "full_name": "b"}'))
    print(person('{"full_name": "b"}'))
    print(batch('{"items": [1, "x", 3, "y"]}'))
    print(batch('{"items": [1, "x"]}'))
    print(batch('{"ids": "x"}'))
    for text in ("0.3", "0.0000000001", "1000000000.3", "0.25"):
        print(price('{"amount": ' + text + "}"))
    for amount in (0.3, 0.0000000001, 1000000000.3, 0.25):
        print(priced(amount))


if __name__ == "__main__":
    main()
