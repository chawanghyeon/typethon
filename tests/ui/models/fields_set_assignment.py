from pydantic import BaseModel


class Item(BaseModel):
    name: str
    price: float = 0.0


def main() -> None:
    item = Item(name="a")
    item.price = 2.0
    print(item.model_fields_set)


if __name__ == "__main__":
    main()
