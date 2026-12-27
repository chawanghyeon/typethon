import json
from typing import Any


def sorted_out(row: dict[str, Any]) -> dict[str, Any]:
    made: dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, int):
            made[key] = value
            made[f"{key}+"] = [value, value + 1]
        elif isinstance(value, str):
            made[key.upper()] = value
        elif isinstance(value, dict):
            made[f"{key}{len(value)}"] = value
    return made


def tables_of(items: list[Any]) -> list[Any]:
    found: list[Any] = []
    for item in items:
        if isinstance(item, list):
            found.append(item)
        if isinstance(item, float):
            found.append(item)
    return found


def first_text(items: list[Any]) -> Any:
    for item in items:
        if isinstance(item, str):
            return item
    return None


def main() -> None:
    row: dict[str, Any] = json.loads('{"a": true, "b": 2, "c": false, "d": "x", "e": {"n": 1}, "f": null}')
    print(sorted_out(row))
    print(json.dumps(sorted_out(row)))
    items: list[Any] = json.loads('[1, [2, "y"], 2.5, "z", []]')
    print(tables_of(items), first_text(items), first_text([]))
    print(row, items)


if __name__ == "__main__":
    main()
