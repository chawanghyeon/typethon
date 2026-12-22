from pydantic import BaseModel


class Item(BaseModel):
    name: str
    tags: list[str] = []


def main() -> None:
    item = Item(name="a")
    names = {"name"}
    print(item.model_dump_json(include=names))
    print(item.model_dump_json(exclude={"tags": {0}}))
    print(item.model_dump_json(include={"tags": {1: True}}))
    print(item.model_dump_json(exclude={"__all__": True}))


if __name__ == "__main__":
    main()
