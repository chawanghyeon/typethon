from pydantic import BaseModel


class Item(BaseModel):
    name: str


def main() -> None:
    item = Item(name="a")
    print(item.model_dump())
    print(Item.model_validate({"name": "b"}))


if __name__ == "__main__":
    main()
