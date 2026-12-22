from pydantic import BaseModel as Model
from pydantic import Field as F


class Item(Model):
    name: str = F(min_length=1)
    size: float = 1.5


def main() -> None:
    item = Item(name="a")
    print(item.name, item.size)
    print(item.model_dump_json())


if __name__ == "__main__":
    main()
