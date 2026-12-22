from typing import Literal

from pydantic import BaseModel, Field, ValidationError


class Cat(BaseModel):
    kind: Literal["cat"] = "cat"
    lives: int = 9


class Dog(BaseModel):
    kind: Literal["dog"] = "dog"
    bark: str


class Owner(BaseModel):
    name: str
    pet: Cat | Dog = Field(discriminator="kind")
    spare: Cat | Dog | None = Field(default=None, discriminator="kind")


def read(text: str) -> str:
    try:
        return repr(Owner.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(read('{"name": "a", "pet": {"kind": "cat", "lives": 3}}'))
    print(read('{"name": "b", "pet": {"kind": "dog", "bark": "wuf"}, "spare": {"kind": "cat"}}'))
    print(read('{"name": "c", "pet": {"kind": "bird"}}'))
    print(read('{"name": "d", "pet": {"lives": 1}}'))
    print(read('{"name": "e", "pet": {"kind": "dog", "bark": 5}, "spare": {"kind": "cat", "lives": "x"}}'))
    print(read('{"name": "f", "pet": 3}'))
    owner = Owner(name="g", pet=Dog(bark="grr"))
    print(owner.model_dump_json())
    print(Owner(name="h", pet=Cat(), spare=Dog(bark="b")).model_dump_json())


if __name__ == "__main__":
    main()
