from enum import Enum, IntEnum

from pydantic import BaseModel, ValidationError


class Color(Enum):
    RED = "red"
    CRIMSON = RED
    BLUE = "blue"


class Rank(IntEnum):
    LOW = 1
    HIGH = 2
    BOTTOM = LOW


class Paint(BaseModel):
    color: Color = Color.CRIMSON
    rank: Rank = Rank.BOTTOM


def read(text: str) -> str:
    try:
        return repr(Paint.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(repr(Paint()))
    print(read('{"color": "red", "rank": 1}'))
    print(read('{"color": "green", "rank": 3}'))
    print(Paint.model_json_schema())
    print(Paint(color=Color.CRIMSON).model_dump_json())
    print([c.name for c in Color], len(Rank))


if __name__ == "__main__":
    main()
