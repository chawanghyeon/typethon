from pydantic import BaseModel, Field, ValidationError

from typethon import own


class Sizes(BaseModel):
    names: list[str] = Field(min_length=1, max_length=2)
    ids: set[int] = Field(min_length=1, max_length=2)
    table: dict[str, int] = Field(min_length=1, max_length=2)


def built(names: own[list[str]], ids: own[set[int]], table: own[dict[str, int]]) -> None:
    try:
        print(Sizes(names=names, ids=ids, table=table).table)
    except ValidationError as e:
        print(e)


def read(text: str) -> None:
    try:
        print(Sizes.model_validate_json(text).table)
    except ValidationError as e:
        print(e)


def main() -> None:
    built(["a"], {1}, {"a": 1})
    built([], set(), {})
    built(["a", "b", "c", "d"], {1, 2, 3, 4}, {"a": 1, "b": 2, "c": 3, "d": 4})
    read('{"names": ["a"], "ids": [1], "table": {"a": 1}}')
    read('{"names": [], "ids": [], "table": {}}')
    read('{"names": ["a", "b", "c", "d"], "ids": [1, 2, 3, 4], "table": {"a": 1, "b": 2, "c": 3, "d": 4}}')


if __name__ == "__main__":
    main()
