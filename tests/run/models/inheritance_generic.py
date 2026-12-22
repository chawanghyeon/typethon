from typing import Generic, TypeVar

from pydantic import BaseModel, computed_field

T = TypeVar("T")


class Base(BaseModel):
    id: int


class Item(Base):
    name: str

    @computed_field
    @property
    def title(self) -> str:
        return self.name.upper()


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int


class Node(BaseModel):
    value: int
    next: "Node | None" = None


def main() -> None:
    item = Item(id=1, name="ab")
    print(repr(item), item.title)
    page = Page[Item](items=[item], total=1)
    print(len(page.items), page.total)
    n = Node(value=1, next=Node(value=2))
    print(repr(n))


if __name__ == "__main__":
    main()
