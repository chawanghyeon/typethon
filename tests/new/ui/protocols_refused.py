from dataclasses import dataclass
from typing import Protocol, Self

from typethon import inout


class Shape(Protocol):
    size: int

    def area(self) -> int: ...

    def grow(self: inout[Self], by: int) -> None: ...


@dataclass(frozen=True)
class Dot:
    size: int

    def area(self) -> int:
        return 0


class Mark(Protocol):
    size: int

    def area(self) -> int: ...


class Mute:
    pass


class Wide:
    def __init__(self) -> None:
        self.size: int = 1

    def area(self) -> str:
        return "1"


class Tall:
    def __init__(self) -> None:
        self.size: str = "1"

    def area(self) -> int:
        return 1


class Animal:
    def __init__(self) -> None:
        self.size: int = 1

    def area(self) -> int:
        return 1


class Parrot(Animal):
    def area(self) -> str:  # type: ignore
        return "x"


class Dog(Mark):
    pass


def change(mark: inout[Mark]) -> None:
    mark.size = 2


def either(mark: Mark | Mute) -> int:
    return 1


def main() -> None:
    marks: list[Mark] = [Mute(), Wide(), Tall()]
    marks.append(Animal())
    shape: Shape = Dot(1)
    print(Mark(), isinstance(marks[0], Mark), shape.size)
    print(marks == marks)


if __name__ == "__main__":
    main()
