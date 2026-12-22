from typing import Generic, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T")
M = TypeVar("M", bound=BaseModel)


class Item(BaseModel):
    name: str


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int


class IntPage(Page[int]):
    label: str = "ints"


class Wrapped(Page[T], Generic[T]):
    note: str = ""


class Holder(BaseModel, Generic[M]):
    value: M
    count: int = 1


def read(text: str) -> None:
    try:
        print(repr(Page[Item].model_validate_json(text)))
    except ValidationError as e:
        print(e)


def main() -> None:
    page = Page[Item](items=[Item(name="a")], total=1)
    print(repr(page))
    print(page)
    print(page.model_dump_json())
    print(type(page).__name__)
    read('{"items": [{"name": "b"}], "total": 2}')
    read('{"items": [{"name": 1}], "total": "x"}')
    child = IntPage(items=[1, 2], total=2)
    print(repr(child))
    print(child.model_dump_json())
    wrapped = Wrapped[str](items=["x"], total=1, note="n")
    print(repr(wrapped))
    holder = Holder[Item](value=Item(name="h"))
    print(repr(holder))
    print(holder.model_dump_json())
    try:
        Page[int].model_validate_json('{"items": ["x"], "total": 1}')
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
