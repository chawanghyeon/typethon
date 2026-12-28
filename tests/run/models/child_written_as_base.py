from pydantic import BaseModel, PrivateAttr, computed_field, field_serializer


class Shape(BaseModel):
    name: str
    _rate: int = PrivateAttr(default=3)
    _unit: str = PrivateAttr(default="won")

    def corners(self) -> int:
        return 0

    @computed_field
    @property
    def area(self) -> int:
        return 0

    @computed_field
    @property
    def label(self) -> str:
        return f"{self.name}:{self.corners()}"

    @computed_field(alias="unitPrice")
    @property
    def price(self) -> str | None:
        return None if self._rate == 0 else f"{self._rate} {self._unit}"

    @field_serializer("name")
    def priced(self, value: str) -> str:
        return f"{value} at {self._rate}"


class Square(Shape):
    side: int
    _rate: int = PrivateAttr(default=4)

    def corners(self) -> int:
        return 4

    @computed_field
    @property
    def area(self) -> int:
        return self.side * self.side


class Free(Square):
    _rate: int = PrivateAttr(default=0)

    @computed_field
    @property
    def label(self) -> str:
        return "free " + self.name


class Page(BaseModel):
    shapes: list[Shape]
    first: Square | None = None


def main() -> None:
    page = Page(shapes=[Shape(name="dot"), Square(name="sq", side=3)], first=Free(name="f", side=2))
    print([s.area for s in page.shapes], [s.label for s in page.shapes])
    print(page.model_dump_json())
    print(page.model_dump())
    print(page.model_dump_json(exclude_none=True, by_alias=True))
    print(Free(name="own", side=5).model_dump_json())
    print(Page.model_validate_json('{"shapes": [{"name": "read"}]}').model_dump_json())


if __name__ == "__main__":
    main()
