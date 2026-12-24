import copy
from dataclasses import dataclass

from typethon import inout


@dataclass
class Node:
    name: str
    parent: str | None = None
    size: int | None = None


@dataclass
class Box:
    items: list[int]
    inner: "Box | None" = None


def parsed(text: str | None) -> tuple[str, int] | None:
    if text is None:
        return text
    return text, len(text)


def shown(size: int | None) -> str:
    return "nothing" if size is None else f"{size} long"


def measured(text: str | None) -> str:
    if text is None:
        return shown(text)
    return shown(len(text))


def counted(text: str | None) -> list[int | None]:
    count: int | None = 0
    if text is None:
        count = text
    kept: list[int | None] = [count, 1]
    return kept


def of_path(node: inout[Node]) -> int | None:
    if node.parent is None:
        node.size = node.parent
        return node.parent
    return len(node.parent)


def matched(text: str | None) -> int | None:
    match text:
        case None:
            return text
        case _:
            return len(text)


def chosen(text: str | None) -> int | None:
    return text if text is None else len(text)


def first_named(boxes: list[Box | None], box: Box | None) -> Box | None:
    if box is None:
        return box
    for each in boxes:
        if each is None:
            return each
    return None if box.inner is None else Box([len(box.items)])


def inside(box: Box) -> Box | None:
    if box.inner is None:
        return box.inner
    return Box(copy.deepcopy(box.inner.items))


def main() -> None:
    print(first_named([], None), first_named([None], Box([1])), first_named([Box([2])], Box([3], Box([4]))))
    print(inside(Box([5])), inside(Box([6], Box([7, 8]))))
    print(parsed(None), parsed("abc"), measured(None), measured("abcd"))
    print(counted(None), counted("x"), matched(None), matched("ab"), chosen(None), chosen("a"))
    root, leaf = Node("root", None, 4), Node("leaf", "root", 5)
    print(of_path(root), of_path(leaf), root, leaf)


if __name__ == "__main__":
    main()
