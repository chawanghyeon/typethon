from dataclasses import dataclass, field
from enum import Enum, IntEnum, StrEnum


class Kind(Enum):
    NULL = "null"
    TEXT = "text"


class Level(IntEnum):
    LOW = 1
    HIGH = 5


class Color(StrEnum):
    RED = "red"
    BLUE = "blue"


@dataclass
class Node:
    name: str
    kind: Kind = Kind.NULL
    level: Level = Level.HIGH
    color: Color = Color.RED
    other: Kind | None = Kind.TEXT
    tags: list[str] = field(default_factory=list)


class Reader:
    fallback = Kind.TEXT

    def __init__(self, kind: Kind = Kind.TEXT) -> None:
        self.kind: Kind = kind

    def same(self, kind: Kind = Kind.NULL) -> bool:
        return self.kind == kind


def describe(name: str, kind: Kind = Kind.NULL, *, level: Level = Level.LOW) -> str:
    return f"{name} {kind.name} {level.value}"


def paint(color: str = Color.BLUE, weight: int = Level.HIGH) -> str:
    return f"{color.upper()} {weight + 1}"


def both(pair: tuple[Kind, int] = (Kind.TEXT, 2)) -> str:
    return f"{pair[0].value} {pair[1]}"


def main() -> None:
    node = Node("a")
    print(node.name, node.kind, node.level.value, node.color, node.other, node.tags)
    print(Node("b", Kind.TEXT).kind is Kind.TEXT)
    print(Reader().same(), Reader(Kind.NULL).same(), Reader.fallback)
    print(describe("x"), describe("y", Kind.TEXT, level=Level.HIGH))
    print(paint(), paint(Color.RED, 1))
    print(both(), both((Kind.NULL, 3)))


if __name__ == "__main__":
    main()
