from pydantic import BaseModel, ConfigDict


class Item(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str


def main() -> None:
    item = Item(name="a")
    print(item)
    item.name = "b"


if __name__ == "__main__":
    main()
