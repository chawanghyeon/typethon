from pydantic import BaseModel


class Item(BaseModel):
    name: str
    price: float


def main() -> None:
    a = Item("pen", 1.0)
    b = Item(name="pen", price=1.0, colour="red")
    print(repr(a), repr(b))


if __name__ == "__main__":
    main()
