from typing import Any

from pydantic import BaseModel, ConfigDict, computed_field


class Child(BaseModel):
    n: int


class Parent(BaseModel):
    child: Child

    @computed_field
    @property
    def packed(self) -> str:
        return self.child.model_dump_json()


class Outer(BaseModel):
    parent: Parent
    note: str | None = None


class Row(BaseModel):
    raw: str
    strict: bool

    @computed_field
    @property
    def value(self) -> int:
        if self.strict:
            return int(self.raw)
        try:
            return int(self.raw)
        except ValueError:
            return -1


class Table(BaseModel):
    rows: list[Row]
    note: str | None = None


class Blank(BaseModel):
    note: Any = None
    held: Any = 1

    @computed_field
    @property
    def label(self) -> str | None:
        return None


class Open(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str


def main() -> None:
    outer = Outer(parent=Parent(child=Child(n=1)))
    print(outer.model_dump_json(exclude_none=True))
    print(outer.model_dump_json(exclude={"parent": {"child"}}))
    table = Table(rows=[Row(raw="x", strict=True), Row(raw="5", strict=False)])
    try:
        print(table.model_dump_json(exclude_none=True, exclude={"rows": {"__all__": {"strict"}}}))
    except ValueError:
        print("failed")
    print(outer.model_dump_json())
    print(Table(rows=[Row(raw="7", strict=True), Row(raw="x", strict=False)]).model_dump_json())
    print(Blank().model_dump_json(exclude_none=True))
    print(Blank().model_dump_json())
    print(Open.model_validate_json('{"name": "a", "b": null, "c": 2}').model_dump_json(exclude_none=True))
    more = Open.model_validate_json('{"name": "a", "b": {"x": 1, "y": [2]}, "c": 3, "d": null}')
    print(more.model_dump_json(include={"b"}), more.model_dump_json(exclude={"b": {"x"}}))
    print(more.model_dump_json(exclude={"name", "c"}, exclude_none=True))
    print(more.model_dump_json(include={"name": True, "b": {"y"}}))


if __name__ == "__main__":
    main()
