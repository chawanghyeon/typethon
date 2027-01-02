import json
from typing import NotRequired, TypedDict


class Part(TypedDict):
    n: int
    note: NotRequired[str]


class Row(TypedDict):
    name: str
    parts: list[Part]


def read(text: str) -> None:
    try:
        row: Row = json.loads(text)
        print(row)
    except ValueError as err:
        print(err)


def main() -> None:
    read('{"name": "a"}')
    read('{"name": 3, "parts": [{"note": 1}, {"n": 1, "x": 2}], "more": 1}')
    read("[]")
    read('{"name": "a", "parts": {"a": 1}}')


if __name__ == "__main__":
    main()
