import json
from typing import NotRequired, TypedDict


class Part(TypedDict):
    n: int
    note: NotRequired[str]


class Row(TypedDict):
    name: str
    parts: list[Part]
    size: float | None


class Node(TypedDict):
    tag: str
    under: "list[Node]"


def read(text: str) -> Row:
    return json.loads(text)


def main() -> None:
    row: Row = json.loads('{"size": 1.5, "parts": [{"n": 1}, {"note": "x", "n": 2}], "name": "a"}')
    print(row, list(row), json.dumps(row))
    print("note" in row["parts"][0], row["parts"][1].get("note"), row["parts"][0].get("note", "-"))
    print(json.dumps(row, sort_keys=True), json.dumps({"z": {3: 1, 1: 2}, "b": {10: 1, 9: 2}}, sort_keys=True))
    tree: Node = json.loads('{"tag": "a", "under": [{"tag": "b", "under": []}]}')
    print(tree, tree["under"][0]["tag"])
    rows: dict[str, Row] = json.loads('{"k": {"name": "b", "parts": [], "size": null}}')
    print(rows["k"]["size"] is None, json.dumps(rows))


if __name__ == "__main__":
    main()
