from pydantic import BaseModel, Field


class Item(BaseModel):
    name: str = Field(min_length=3)
    price: float = Field(gt=0)
    tags: list[str] = []


def main() -> None:
    raw = Item.model_construct(name="x", price=-1.0)
    print(repr(raw))
    print(raw.model_dump_json())
    print(list(Item.model_fields))
    print("price" in Item.model_fields, len(Item.model_fields))
    for key in Item.model_fields:
        print(key)
    print(Item.model_json_schema())
    copy = Item(name="abc", price=2.0).model_copy(update={"price": 3.0}, deep=True)
    print(repr(copy))


if __name__ == "__main__":
    main()
