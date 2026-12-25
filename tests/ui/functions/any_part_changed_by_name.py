import json
from typing import Any


def add(node: dict[str, Any], rule: dict[str, Any]) -> int:
    rules = node["p"]["rules"]
    at = None
    for i, held in enumerate(rules):
        if held.get("k") == "last":
            at = i
            break
    if at is not None:
        rules.insert(at, rule)
    else:
        rules.append(rule)
    return len(rules)


def moved(nodes: Any) -> None:
    for node in nodes:
        tags = node["tags"]
        tags.append("x")
        node = {"tags": []}
        print(tags, node)


def shifted(rows: list[Any]) -> None:
    first = rows[0]
    rows.insert(0, {"n": 0})
    first["n"] = 5


def main() -> None:
    shifted([{"n": 1}])
    node = json.loads('{"p": {"rules": [{"k": "a"}, {"k": "last"}]}}')
    print(add(node, {"k": "b"}), node)
    print(add(node, {"k": "c"}), node)
    moved([{"tags": ["a"]}])


if __name__ == "__main__":
    main()
