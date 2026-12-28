from pydantic import BaseModel
from pydantic import BaseModel as Model
from pydantic import Field as F


class Item(BaseModel):
    name: str
    size: float = 1.5


class Box(Model):
    label: str = F(min_length=1)
    item: Item


def main() -> None:
    box = Box(label="a", item=Item(name="b"))
    print(box.label, box.item.name)
    print(box.model_dump_json())


if __name__ == "__main__":
    main()
