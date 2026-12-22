from pydantic import BaseModel, Field, ValidationError


class Item(BaseModel):
    name: str = Field(min_length=2, max_length=10)
    price: float = Field(gt=0)
    qty: int = Field(default=1, ge=0, le=100)
    tags: list[str] = []
    note: str | None = None


def build(name: str, price: float) -> str:
    try:
        return repr(Item(name=name, price=price))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(build("pen", 2.5))
    print(build("a", 2.5))
    print(build("pencil", 0.0))
    a = Item(name="ab", price=1.0)
    b = Item(name="ab", price=1.0)
    a.tags.append("x")
    print(a.tags, b.tags)
    print(repr(a), a == b)


if __name__ == "__main__":
    main()
