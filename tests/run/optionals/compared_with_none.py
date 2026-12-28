import json
from dataclasses import dataclass
from typing import Any


@dataclass
class Point:
    x: int


class Node:
    def __init__(self, name: str | None) -> None:
        self.name: str | None = name


def loud(name: str | None) -> str:
    if None == name:
        return "nobody"
    return name.upper()  # type: ignore


def width(point: Point | None) -> int:
    if point != None:
        return point.x
    return -1


def label(node: Node) -> str:
    return node.name.title() if None != node.name else "unnamed"  # type: ignore


def first(texts: list[str | None]) -> str:
    for text in texts:
        if text == None or text == "":
            continue
        return text.strip()
    return "none"


def held(record: dict[str, Any]) -> None:
    print(record["null"] == None, None != record["one"], None is record["null"])
    print(record.get("null") == None, record.get("one") != None, None == record.get("lost"))
    print(record.get("null") is None, record.get("one") is None, record.get("lost") is not None)


def main() -> None:
    print(loud(None), loud("ann"))
    print(width(None), width(Point(3)))
    print(label(Node(None)), label(Node("pine")))
    print(first([None, "", " a "]), first([]))
    held(json.loads('{"null": null, "one": 1}'))


if __name__ == "__main__":
    main()
