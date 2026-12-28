from typing import Literal

from pydantic import BaseModel, Field, ValidationError


class Own(BaseModel):
    kind: Literal["it's", "own"] = "own"
    size: int = 0


class Other(BaseModel):
    kind: Literal["other"] = "other"


class Box(BaseModel):
    held: list[Own | Other]
    one: Own | Other = Field(discriminator="kind")


def read(one: str) -> None:
    try:
        print(repr(Box.model_validate_json('{"held": [], "one": ' + one + "}")))
    except ValidationError as e:
        print(e.errors(include_url=False))
        print(e)


def main() -> None:
    read('{"kind": "it\'s", "size": 2}')
    read('{"kind": "it\'s", "size": "x"}')
    read('{"kind": "none"}')
    read('{"kind": null}')
    read('{"kind": true}')
    read('{"kind": 5}')


if __name__ == "__main__":
    main()
