from datetime import date

from pydantic import BaseModel


class Row:
    def __init__(self, name: str) -> None:
        self.name = name


class Item(BaseModel):
    name: str


class Event(BaseModel):
    day: date


class Box(BaseModel):
    items: list[str]


def main() -> None:
    print(Item.from_orm(Row("a")))
    print(Item.schema_json())
    print(Item.parse_file("item.json"))
    print(Event(day=date(2026, 1, 2)).dict())
    box = Box(items=["a"])
    other = box.copy()
    other.items.append("b")
    print(repr(box), repr(other))


if __name__ == "__main__":
    main()
