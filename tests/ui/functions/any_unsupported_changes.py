from typing import Any


def changes(data: dict[str, Any], other: Any) -> None:
    data.setdefault("k", 1)
    other.append(1)
    other["k"].append(1)


def ordered(other: Any) -> None:
    other["k"].sort()


def shown_later(node: Any) -> None:
    part = node["a"]
    node["a"]["b"] = 1
    print(part)


def changed_apart(node: Any) -> None:
    held = node["c"]
    held["d"] = 2
    print(node)


def changed_in_loop(node: Any) -> None:
    for item in node["rows"]:
        item["seen"] = True
    print(node)


def main() -> None:
    changes({"a": 1}, {"b": 2})
    changed_in_loop({"a": {}, "c": {}, "rows": []})


if __name__ == "__main__":
    main()
