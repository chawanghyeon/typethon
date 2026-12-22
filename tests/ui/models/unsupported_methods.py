from pydantic import BaseModel


class Item(BaseModel):
    name: str


def main() -> None:
    item = Item(name="a")
    print(Item.model_rebuild())
    print(item.parse_raw("x"))


if __name__ == "__main__":
    main()
