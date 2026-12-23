import json
from typing import Any


def depth(node: Any) -> int:
    count = 0
    while isinstance(node, dict):
        count += 1
        node = node.get("next")
    return count


def total(node: Any) -> int:
    if isinstance(node, bool):
        return 0
    if isinstance(node, int):
        return node
    if isinstance(node, list):
        return sum([total(item) for item in node])
    if isinstance(node, dict):
        return sum([total(item) for item in node.values()])
    return 0


def main() -> None:
    data = json.loads('{"next": {"next": {"n": 3}}, "xs": [1, true, [2, "x"]], "n": 4}')
    print(depth(data), total(data))
    print(data)
    for value in json.loads("[true, 7, false]"):
        if isinstance(value, int):
            items = [value]
            table = {"v": value}
            kept = value
            print(items, table, kept, value, value + 1)
    tags: list[str] = ["a"]
    print(json.dumps({"tags": tags, "n": 1}), tags)


if __name__ == "__main__":
    main()
