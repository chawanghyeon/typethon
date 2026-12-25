import copy
from dataclasses import dataclass
from typing import Any

from typethon import own


@dataclass
class Named:
    title: str
    size: int
    tags: list[str]


class Shape:
    def name(self) -> str:
        return "shape"


class Square(Shape):
    def __init__(self, side: int) -> None:
        self.side: int = side

    def name(self) -> str:
        return f"square {self.side}"


def read(result: dict[str, Any], name: str, count: int, kept: Named, xs: list[int]) -> None:
    print(result.get("a", name), result.get("b", name), result.get("b", count))
    print(f"{result.get('b', name)} {result.get('a', count)}", result.get("b", kept.title), result.get("b", kept.tags))
    found = result.get("b", kept.size)
    print(found, result.get("b", xs), result.get("b", xs[0]), name, count, kept.tags)


def mixed(table: dict[str, int | str], name: str, count: int) -> None:
    print(table.get("a", name), table.get("b", name), table.get("b", count))
    held = table.get("b", name)
    print(held)


def held(table: dict[str, list[Any]], xs: list[str]) -> None:
    print(table.get("a", xs), table.get("b", xs), xs)


def shapes(table: dict[str, Shape], one: own[Square]) -> None:
    print(table.get("a", copy.deepcopy(one)).name(), table.get("b", one).name())


def main() -> None:
    read({"a": 1}, "files", 7, Named("t", 3, ["x"]), [4])
    mixed({"a": 1}, "files", 7)
    held({"a": [1, "b"]}, ["y"])
    shapes({"a": Shape()}, Square(2))


if __name__ == "__main__":
    main()
