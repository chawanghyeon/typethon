import json
from typing import Any

from typethon import inout


def flatten(value: Any, prefix: str, out: inout[dict[str, Any]]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            flatten(child, f"{prefix}.{key}" if prefix else key, out)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            flatten(child, f"{prefix}[{i}]", out)
    else:
        out[prefix] = value


def texts(value: Any, found: inout[list[str]]) -> None:
    if isinstance(value, str):
        found.append(value)
    elif isinstance(value, dict):
        for child in value.values():
            texts(child, found)
    elif isinstance(value, list):
        for item in value:
            texts(item, found)


def main() -> None:
    owner = '{"name": "kim", "tags": ["a", {"b": null}]}'
    text = '{"id": 7, "owner": ' + owner + ', "ok": true, "rate": 1.0, "none": [], "e": {}}'
    data = json.loads(text)
    flat: dict[str, Any] = {}
    flatten(data, "", flat)
    print(flat)
    for path, leaf in flat.items():
        print(path, leaf)
    found: list[str] = []
    texts(data, found)
    print(found)
    deep = json.loads("[" * 40 + "1" + "]" * 40)
    nested: dict[str, Any] = {}
    flatten(deep, "x", nested)
    print(nested)


if __name__ == "__main__":
    main()
