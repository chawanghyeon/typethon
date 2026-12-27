import copy
from dataclasses import dataclass
from typing import Generic, TypeVar

from typethon import own

T = TypeVar("T")
U = TypeVar("U")


@dataclass
class Box(Generic[T]):
    value: T

    @property
    def doubled(self) -> list[T]:
        return copy.deepcopy([self.value, self.value])

    @staticmethod
    def label() -> str:
        return "box"

    def same(self, other: "Box[T]") -> bool:
        return self.value == other.value


def wrap(x: own[T]) -> Box[T]:
    return Box(x)


def wrap_all(xs: list[T]) -> list[Box[T]]:
    return [Box(copy.deepcopy(x)) for x in xs]


def unwrap(boxes: list[Box[U]]) -> list[U]:
    return copy.deepcopy([b.value for b in boxes])


def describe(b: Box[int] | None) -> str:
    if b is None:
        return "none"
    match b:
        case Box(value=0):
            return "zero"
        case Box(value=v):
            return f"box {v}"


def main() -> None:
    a = wrap(3)
    b = Box(3)
    print(a == b, a.same(b), a.doubled, Box.label(), copy.deepcopy(a))
    boxes = wrap_all(["x", "y"])
    print(boxes, unwrap(boxes), sorted(wrap_all([3, 1, 2]), key=lambda x: x.value))
    print(describe(None), describe(Box(0)), describe(Box(5)))
    nested = Box(Box(1.5))
    print(nested.value.value, nested)


if __name__ == "__main__":
    main()
