import copy
import json
from typing import Any

from typethon import inout


def grow(data: inout[Any], key: str) -> None:
    data[key] = [1, "two", {"three": 3.5}]
    data.update({"n": len(data)})


def main() -> None:
    data = json.loads('{"name": "pen", "tags": ["a"], "size": {"w": 1}, "n": 3}')
    data["price"] = 1.5
    data["name"] = "é pen"
    data["note"] = None
    print(data)
    del data["n"]
    print(data, len(data))
    data.update({"color": "red", "price": 2})
    print(data["color"], data["price"], list(data.keys()))
    print(data.pop("color", None), data.pop("missing", "none"), "color" in data)
    tags = json.loads('["a"]')
    tags.append("b")
    tags.append({"k": [1, 2]})
    data["tags"] = copy.deepcopy(tags)
    print(data["tags"], len(data["tags"]), tags)
    grow(data, "more")
    print(data["more"][2])
    try:
        del data["missing"]
    except KeyError as e:
        print("KeyError", e)
    try:
        tags[9] = 1
    except IndexError as e:
        print("IndexError", e)
    text = json.loads('"s"')
    try:
        text.update({"a": 1})
    except AttributeError:
        print("AttributeError")
    try:
        data.append(1)
    except AttributeError:
        print("AttributeError")

    base = {"id": 1, "label": "x"}
    merged = {"extra": [1, "two"], **json.loads('{"a": 1, "b": [true, null]}'), "label": "y"}
    print(merged)
    rows: list[Any] = [{"a": 1}, {"b": "two"}, [3, 4.5]]
    rows.append(base)
    rows[0]["c"] = 3
    print(rows, json.dumps(rows[0]))
    names: list[str] = json.loads('{"names": ["p", "q"]}')["names"]
    names.append("r")
    print(names)


if __name__ == "__main__":
    main()
