from pydantic import BaseModel


class Item(BaseModel):
    name: str


def main() -> None:
    item = Item(name="a")
    print(Item.model_construct(name="b"))
    print(item.model_json_schema())


if __name__ == "__main__":
    main()
