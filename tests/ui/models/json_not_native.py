import json
from typing import Any

from pydantic import BaseModel


class Item(BaseModel):
    name: str
    tags: list[str] = []


def main() -> None:
    item = Item(name="a")
    changed = item.model_copy(update={"name": 1})
    box: dict[str, Any] = {"item": item}
    print(json.dumps(item), json.dumps({1, 2}), changed, box)


if __name__ == "__main__":
    main()
