import copy
import json
from typing import Any

from typethon import own


class Box:
    def __init__(self, value: own[Any]) -> None:
        self.value: Any = value

    def size(self) -> int:
        if isinstance(self.value, str):
            return len(self.value.strip())
        if isinstance(self.value, list):
            return len(self.value)
        return 0


def tests(value: Any) -> list[str]:  # noqa: C901
    found: list[str] = []
    if isinstance(value, dict):
        found.append("dict")
    if isinstance(value, list):
        found.append("list")
    if isinstance(value, str):
        found.append("str")
    if isinstance(value, int):
        found.append("int")
    if isinstance(value, float):
        found.append("float")
    if isinstance(value, bool):
        found.append("bool")
    if isinstance(value, (int, float)):
        found.append("number")
    if isinstance(value, dict | list):
        found.append("container")
    if value is None:
        found.append("None")
    if type(value) is int:
        found.append("exactly int")
    if type(value) is not str:
        found.append("not str")
    return found


def described(value: Any) -> str:  # type: ignore  # noqa: PLR0911
    match value:
        case None:
            return "nothing"
        case bool(flag):
            return f"flag {flag}"
        case int(n):
            return f"number {n + 1}"
        case float(x):
            return f"real {x / 2}"
        case "stop":
            return "the word stop"
        case str(text):
            return text.upper()
        case list():
            return f"{len(value)} items"
        case dict():
            return ",".join(sorted([key for key in value]))


def names_in(d: dict[str, Any]) -> list[str]:
    return sorted([key for key in d])


def leaves_of(data: Any) -> int:
    def walk(node: Any) -> int:
        if isinstance(node, dict):
            total = 0
            for child in node.values():
                total += walk(child)
            return total
        if isinstance(node, list):
            return sum([walk(item) for item in node])
        return 1

    return walk(data)


def main() -> None:  # noqa: C901
    for item in json.loads('[{"a": 1}, [1], "s", "12", 1, -5, 1.0, 1e300, true, false, null, {}, [], ""]'):
        print(type(item).__name__, tests(item), described(item))
    print(described("stop"))

    data = json.loads('{"name": " pen ", "tags": ["x", 1, "y", null], "size": {"w": 2, "h": 3}, "on": true, "n": 41}')
    if isinstance(data, dict):
        data["added"] = 2
        data.update({"more": [1, 2]})
        print(names_in(data), len(data), "name" in data, data["size"])
        for key, value in data.items():
            print(key, value)
            if isinstance(value, dict):
                fresh = copy.deepcopy(value)
                fresh["seen"] = True
                print(fresh, value)
    print(data)

    tags = data["tags"]
    if isinstance(tags, list):
        print([tag for tag in tags if isinstance(tag, str)], tags[1:3], tags[-1], len(tags))
        for i, tag in enumerate(tags):
            if isinstance(tag, int):
                print(i, tag + 10)
    name = data["name"]
    if not isinstance(name, str):
        raise TypeError("the name is not a str")
    print(name.strip() + "!", name[1], name == " pen ", "e" in name)
    if isinstance(n := data.get("n"), int):
        print(n + 1, n > 40, n // 2)
    on = data["on"]
    if isinstance(on, int):
        print(on, str(on), f"{on}", on + 1)
    kept: dict[str, Any] = {}
    if isinstance(on, bool):
        kept["on"] = on
    print(kept, leaves_of(data), Box(data["name"]).size(), Box(tags).size(), Box(None).size())


if __name__ == "__main__":
    main()
