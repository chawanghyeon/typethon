from typing import Any

from pydantic import BaseModel, Extra, Field, ValidationError


class Item(BaseModel):
    name: str
    size: int = Field(default=1, alias="itemSize")
    note: str | None = None

    class Config:
        extra = Extra.forbid
        populate_by_name = True


class Box(BaseModel):
    label: str
    items: list[Item] = []


class Page(BaseModel):
    number: int


class CopiedPage(Page):
    copy: int  # type: ignore


class Row:
    def __init__(self, key: str) -> None:
        self.key: str = key

    def dict(self) -> str:
        return "row " + self.key


Box.update_forward_refs()


def main() -> None:
    item = Item(name="pen", itemSize=3)
    print(item.dict())
    print(item.dict(by_alias=True, exclude_none=True))
    print(item.dict(exclude={"note"}))
    print(item.json())
    print(item.json(by_alias=True, include={"name", "size"}))
    print(repr(item.copy()))
    print(repr(item.copy(update={"name": "cup"})))
    data: dict[str, Any] = {"label": "b", "items": [{"name": "a", "size": 2}]}
    box = Box.parse_obj(data)
    print(repr(box))
    print(repr(box.copy(deep=True)))
    print(repr(Box.parse_raw('{"label": "raw"}')))
    print(repr(Item.construct(name="free", size=9, note=None)))
    print(sorted(Item.__fields__))
    print(Item.schema())
    for text in ('{"label": 1}', '{"label"', '{"label": "x", "items": [{"name": "a", "more": 1}]}'):
        try:
            Box.parse_raw(text)
        except ValidationError as error:
            print(error)
    print(Row("k").dict())
    print(CopiedPage(number=1, copy=2).copy)


if __name__ == "__main__":
    main()
