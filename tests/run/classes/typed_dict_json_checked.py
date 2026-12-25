import json
from typing import NotRequired, TypedDict


class Row(TypedDict):
    id: int
    name: str
    tags: NotRequired[list[str]]


def read(text: str) -> list[Row]:
    return json.loads(text)


def main() -> None:
    texts = [
        '[{"name": "a", "id": 1}]',
        '[{"name": "a", "id": 1, "tags": ["x"]}, {"id": 2}]',
        '[{"name": "a", "id": "one"}]',
        '[{"name": "a", "id": 1, "tags": null}]',
        '[{"name": "a", "id": 1, "size": 2}]',
        '[["id", 1]]',
        '{"name": "a", "id": 1}',
    ]
    for text in texts:
        try:
            print(read(text))
        except ValueError:
            print("refused")


if __name__ == "__main__":
    main()
