from dataclasses import dataclass, field
from typing import NotRequired, TypedDict


class Links(TypedDict):
    self: str
    next: NotRequired[str]


class Cell(TypedDict):
    value: int
    count: int
    digit: NotRequired[int]
    default: NotRequired[int]


@dataclass
class Node:
    self: str
    tags: list[str] = field(default_factory=list)

    def label(self) -> str:
        return self.self + str(len(self.tags))


def main() -> None:
    page: Links = {"self": "/a"}
    print(page, page["self"], page.get("next", "none"))
    page["next"] = "/b"
    if "next" in page:
        page["self"] = page["next"] + page["self"]
    print(page)
    cell: Cell = {"count": 2, "value": 1}
    cell["digit"] = 7
    cell["value"] += cell["count"]
    print(cell, cell.get("default", 4), cell.get("digit", 5))
    print(cell == {"value": 3, "count": 2, "digit": 7}, "default" in cell)
    print(cell.pop("digit"), cell)
    node = Node("n")
    print(node, node.label(), Node(self="m", tags=["t"]))


if __name__ == "__main__":
    main()
