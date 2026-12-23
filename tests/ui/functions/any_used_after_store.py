import copy
import json
from typing import Any


def typed() -> None:
    tags: list[str] = ["a"]
    data: dict[str, Any] = {"tags": tags}
    print(data, tags)


def stored() -> None:
    data: Any = json.loads('{"n": 1}')
    tags: Any = json.loads('["a"]')
    data["tags"] = tags
    print(data, tags)


def added() -> None:
    rows: Any = json.loads("[]")
    row: Any = json.loads('{"k": 1}')
    rows.append(row)
    print(rows, row)


def bound() -> None:
    data: Any = json.loads("[1]")
    if isinstance(data, list):
        items: list[Any] = data
        items.append(3)
        print(items, data)


def main() -> None:
    typed()
    stored()
    added()
    bound()


if __name__ == "__main__":
    main()
