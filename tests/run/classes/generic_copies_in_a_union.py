from dataclasses import dataclass
from typing import Generic, Self, TypeVar

from typethon import inout

T = TypeVar("T")


@dataclass
class Box(Generic[T]):
    value: T
    opened: int = 0

    def open(self: inout[Self]) -> str:
        self.opened += 1
        return f"{self.value}/{self.opened}"

    def label(self) -> str:
        return f"box of {self.value!r}"


def shown(b: Box[int] | Box[str]) -> str:
    return b.label() + f" opened {b.opened}"


def main() -> None:
    boxes: list[Box[int] | Box[str]] = [Box(1), Box("a"), Box(2)]
    print([shown(b) for b in boxes])
    print([b.opened + 1 for b in boxes])
    print(boxes[0].label(), boxes[1].label(), boxes[0] == boxes[2])
    one = Box("z")
    print(one.open(), one.open(), shown(one))
    print(boxes)


if __name__ == "__main__":
    main()
