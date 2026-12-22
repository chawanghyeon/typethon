from pydantic import BaseModel


class Item(BaseModel):
    name: str


def main() -> None:
    info = Item.model_fields["name"]
    print(info)


if __name__ == "__main__":
    main()
