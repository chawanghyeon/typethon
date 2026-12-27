from typing import NamedTuple

import tinypkg
from tinypkg import vec


class Item(NamedTuple):
    size: int
    name: str


def smallest(items: list[Item]) -> str:
    try:
        tinypkg.fail("coded")
    except tinypkg.CodedError as e:
        first = min(items, key=lambda e: e.size)
        code: int = e.code
        return f"{first.name} {code}"
    return "none"


def sizes(words: list[str]) -> str:
    try:
        tinypkg.fail("coded")
    except tinypkg.CodedError as e:
        found = [len(e) for e in words]
        code: int = e.code
        return f"{found} {code} {e}"
    return "none"


def counted(words: list[str]) -> int:
    found = [len(vec) for vec in words]
    return sum(found) + len(vec(1, 2, 3))


def written(format: str) -> str:
    return format + "!"


def padded() -> str:
    text: str = format(tinypkg.box(7).total(), "03d")
    return text


def main() -> None:
    print(smallest([Item(3, "c"), Item(1, "a"), Item(2, "b")]))
    print(sizes(["a", "bcd"]), counted(["a", "bcd"]))
    print(written("a"), padded())
