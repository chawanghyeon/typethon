from typing import Any


def names(tables: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for name in tables:
        found[name] = list(tables[name])
    return found


def main() -> None:
    print(names({"a": {"x": 1, "y": [2]}, "b": {}}))
    held: dict[str, Any] = {"x": [1], "y": None}
    rows: list[Any] = [1, "a", [2]]
    keys = [list(held)]
    print(keys, list(held), [*held], tuple(held), sorted(held), list(rows), [*rows, 3])


if __name__ == "__main__":
    main()
