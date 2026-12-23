from enum import Enum, IntEnum

from pydantic import BaseModel, ValidationError


class Level(Enum):
    low = 1
    high = 2


class Rank(IntEnum):
    first = 1
    second = 2


class Task(BaseModel):
    level: Level = Level.low
    rank: Rank = Rank.first


def read(text: str) -> str:
    try:
        return Task.model_validate_json(text).model_dump_json()
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(read('{"level": 2, "rank": 2}'))
    print(read('{"level": "1"}'))
    print(read('{"level": true}'))
    print(read('{"level": 9}'))
    print(read('{"rank": "2"}'))


if __name__ == "__main__":
    main()
