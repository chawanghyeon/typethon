from enum import Enum, IntEnum, StrEnum

from pydantic import BaseModel, TypeAdapter, ValidationError


class Color(Enum):
    RED = "red"


class Kind(StrEnum):
    BIG = "big"


class Rank(IntEnum):
    LOW = 1


class Mode(str, Enum):
    ON = "on"


class Mixed(BaseModel):
    value: Rank | tuple[int, str]


color = TypeAdapter(Color)
kinds = TypeAdapter(list[Kind])
ranks = TypeAdapter(dict[str, Rank])
mode = TypeAdapter(Mode)
pair = TypeAdapter(tuple[int, str])
row = TypeAdapter(tuple[int, ...])


def main() -> None:
    try:
        color.validate_json('"blue"')
    except ValidationError as e:
        print(e)
    try:
        kinds.validate_json('["big", "small"]')
    except ValidationError as e:
        print(e)
    try:
        ranks.validate_json('{"a": 1, "b": 2}')
    except ValidationError as e:
        print(e)
    try:
        mode.validate_json('"off"')
    except ValidationError as e:
        print(e)
    for text in ['["x", 1, 2]', '["x", 1]', "[1]"]:
        try:
            print(pair.validate_json(text))
        except ValidationError as e:
            print(e)
    try:
        row.validate_json('[1, "x"]')
    except ValidationError as e:
        print(e)
    for text in ['{"value": 4}', '{"value": [1, "a", 2]}']:
        try:
            print(Mixed.model_validate_json(text))
        except ValidationError as e:
            print(e)


if __name__ == "__main__":
    main()
