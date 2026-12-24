from typing import Annotated, Literal, TypeAlias

from pydantic import BaseModel, Field, ValidationError

Kind = Literal["pulse", "sleep"]
Kinds = list[Kind]
Table: TypeAlias = dict[str, Kinds]
Maybe = Kind | None
Limit = 5


class Entry(BaseModel):
    kind: Kind
    others: Kinds = []
    last: Maybe = None
    note: Annotated[Maybe, Field(description="one more")] = None


def first(table: Table, name: str) -> Maybe:
    held = table.get(name)
    return held[0] if held else None


def main() -> None:
    table: Table = {"a": ["sleep", "pulse"], "b": []}
    print(first(table, "a"), first(table, "b"), Limit)
    print(repr(Entry(kind="pulse", others=["sleep"], last="sleep")))
    try:
        print(repr(Entry.model_validate_json('{"kind": "steps", "others": ["x"], "last": 3}')))
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
