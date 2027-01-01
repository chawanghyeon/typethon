from dataclasses import dataclass
from enum import Enum
from typing import Generic, Literal, Self, TypeVar

from typethon import inout

K = TypeVar("K")
V = TypeVar("V")


class Mode(Enum):
    FAST = 1
    SLOW = 2


@dataclass(frozen=True)
class Point:
    x: int


class Counter(Point):
    def __init__(self, x: int) -> None:
        super().__init__(x)
        self.seen: int = 0

    def add(self: inout[Self]) -> None:
        self.seen += self.x


@dataclass
class Pair(Generic[K, V]):
    first: K
    second: V


@dataclass
class Flip(Pair[V, K]):
    pass


def shown(value: bool | Mode | list[int]) -> str:
    match value:
        case True:
            return "yes"
        case False:
            return "no"
        case Mode.FAST | Mode.SLOW:
            return "mode"
        case list(items):
            return f"{len(items)} items"


def is_flip(p: Pair[str, int]) -> bool:
    return isinstance(p, Flip)


def main() -> None:
    print(shown(True), shown(Mode.SLOW), shown([1, 2]))
    flipped: Flip[str, int] = Flip("a", 1)
    print(is_flip(Pair("a", 1)), is_flip(flipped))
    counter = Counter(3)
    counter.add()
    print(counter.seen)
    left: set[Literal["a", "b"]] = {"a", "b"}
    left -= {"a"}
    print(left)


if __name__ == "__main__":
    main()
