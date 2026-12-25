import json
from collections import Counter, OrderedDict
from typing import Any


class Shelf:
    def __init__(self) -> None:
        self.found: dict[str, list[int]] = {"b": [1], "a": [2, 3]}


def rows(found: dict[str, dict[str, str]]) -> list[str]:
    out: list[str] = []
    for i, (name, fm) in enumerate(found.items()):
        if name == "skip":
            continue
        out.append(f"{i} {name} {fm.get('a')}")
    return out


def main() -> None:
    print(rows({"b": {"a": "1"}, "skip": {}, "a": {}}))
    shelf = Shelf()
    for i, (key, values) in enumerate(shelf.found.items(), start=5):
        print(i, key, values)
    print([f"{i}{k}{len(v)}" for i, (k, v) in enumerate(shelf.found.items())])
    counts = Counter("abca")
    print({k: (i, n) for i, (k, n) in enumerate(counts.items())})
    for (a, x), (b, y) in zip(counts.items(), shelf.found.items(), strict=False):
        print(a, x, b, y)
    ordered = OrderedDict([("x", 1), ("y", 2)])
    for at, (k, n) in enumerate(ordered.items()):
        print(at, k, n)
    data: Any = json.loads('{"a": {"k": [1], "l": 2}}')
    for at, (k, v) in enumerate(data["a"].items()):
        print(at, k, v)


if __name__ == "__main__":
    main()
