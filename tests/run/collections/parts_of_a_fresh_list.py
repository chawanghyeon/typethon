from dataclasses import dataclass
from typing import Any


@dataclass
class Shelf:
    names: list[str]


def rows() -> list[dict[str, Any]]:
    return [{"msg": "a", "tags": ["x"], "n": 1}, {"msg": "b", "tags": [], "n": 2}]


def shelves() -> list[dict[str, list[str]]]:
    return [{"a": ["x"]}, {"a": ["y", "z"]}]


def main() -> None:
    print([row["msg"] for row in rows()])
    print([row["tags"] for row in rows() if row["n"] == 1], len([row["tags"] for row in rows()]))
    print([shelf["a"] for shelf in shelves()], {len(shelf): shelf["a"] for shelf in shelves()})
    kept = [shelf["a"] for shelf in shelves()]
    kept[0].append("w")
    print(kept)
    print([shelf for shelf in shelves()], [shelf.names for shelf in [Shelf(["q"]), Shelf([])]])
    for shelf in [shelf["a"] for shelf in shelves()]:
        print(shelf)


if __name__ == "__main__":
    main()
