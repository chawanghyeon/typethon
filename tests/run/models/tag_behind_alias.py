from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Cat(BaseModel):
    kind: Literal["cat"] = Field(alias="petType")
    lives: int = 9


class Dog(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    kind: Literal["dog", "wolf"] = Field(alias="petType")
    bark: str = "wuf"


class Owner(BaseModel):
    pets: list[Cat | Dog] = []
    pet: Cat | Dog = Field(discriminator="kind")


def read(text: str) -> str:
    try:
        return repr(Owner.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(read('{"pet": {"petType": "cat", "lives": 3}}'))
    print(read('{"pet": {"petType": "wolf"}, "pets": [{"petType": "dog"}]}'))
    print(read('{"pet": {"kind": "cat"}}'))
    print(read('{"pet": {"kind": "dog"}}'))
    print(read('{"pet": {"bark": "x"}}'))
    print(read('{"pet": {"petType": "bird"}}'))
    print(read('{"pet": {"petType": "cat", "lives": "x"}}'))
    print(Owner.model_json_schema()["properties"]["pet"])


if __name__ == "__main__":
    main()
