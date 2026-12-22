from datetime import datetime
from typing import Any

from pydantic import BaseModel


class Item(BaseModel):
    name: str


def main() -> None:
    item = Item(name="pen")
    results: dict[str, Any] = {"item": item}
    print(results["item"].name)
    stamp: Any = datetime(2020, 1, 1)
    print(stamp)


if __name__ == "__main__":
    main()
