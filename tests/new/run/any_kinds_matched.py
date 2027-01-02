import json
from collections.abc import Sequence
from typing import Any

SORTS = ("a", "b")
ROWS: tuple[int, ...] = (1, 2)


def told(value: Any) -> str:
    match value:
        case None:
            return "nothing"
        case True:
            return "yes"
        case bool():
            return "no"
        case "stop":
            return "the word"
        case int(n) if n > 9:
            return f"large {n}"
        case int(n):
            return f"small {n}"
        case float() | str():
            return f"plain {value}"
        case list():
            return f"{len(value)} items"
        case dict():
            return ",".join([key for key in value])
        case tuple():
            return "a pair"


def holds_more(value: Any) -> bool:
    return isinstance(value, dict | list)


def flags(x: bool | None, y: bool, z: bool | str) -> None:
    print(x is True, x is False, x is not True, y is True, y is not False, z is True, z is False)


def sorts(names: Sequence[str] = SORTS, more: Sequence[int] = ROWS, rest: Any = ["@all"]) -> str:  # noqa: B006
    return f"{','.join(names)} {sum(more)} {json.dumps(rest)}"


def changed() -> None:
    data: dict[str, Any] = {"tools": None}
    data["tools"] = []
    data["tools"].append({"name": "x"})
    data["mixed"] = [1, "two", {"three": 3.5}]
    data["tools"][0]["deep"] = {"a": [], "b": 1}
    print(data)
    print(data["mixed"] == [1, "two", {"three": 3.5}], data["tools"] == [], data["tools"] != [1, "x"])
    whole: Any = json.loads('{"a": 1, "b": [true, null]}')
    merged = {"extra": [1, "two"], **whole, "label": "y"}
    print(merged, whole)


def main() -> None:
    values: list[Any] = [None, True, False, "stop", 10, 3, 1.5, "go", [1], {"k": 1, "l": 2}, (1, 2)]
    for value in values:
        print(told(value), holds_more(value), value is True, value is not False)
    flags(None, True, "a")
    flags(False, False, False)
    flags(True, True, True)
    print(sorts(), sorts(["z"]), sorts(more=[5]))
    changed()
    counts = {"a": 1, "b": 2}
    print(dict(counts.items()), dict(sorted(counts.items())))


if __name__ == "__main__":
    main()
