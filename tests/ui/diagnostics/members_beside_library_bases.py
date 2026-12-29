from abc import ABC, abstractmethod
from collections.abc import Iterator, MutableSequence
from typing import Generic, Protocol, TypeVar

T = TypeVar("T")


class Shape(ABC):
    def __init__(self, name: str) -> None:
        self.name = name

    @abstractmethod
    def area(self) -> float: ...

    def bad(self) -> str:
        return self.name + 1

    def grow(self) -> None:
        self.name += "x"


class Square(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("sq")
        self.side = side

    def area(self) -> float:
        return self.side**2


class Named(Protocol):
    name: str

    def shown(self) -> str: ...


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self, item: T) -> None:
        self.items.append(item)

    def bad(self) -> int:
        return "a" + 1


class Names(MutableSequence[str]):
    def __init__(self) -> None:
        self.held = ["a"]

    def __getitem__(self, i: int) -> str:
        return self.held[i]

    def __setitem__(self, i: int, value: str) -> None:
        self.held[i] = value

    def __delitem__(self, i: int) -> None:
        del self.held[i]

    def __len__(self) -> int:
        return len(self.held)

    def insert(self, i: int | slice, value: str) -> None:
        self.held.insert(i, value)

    def bad(self) -> int:
        return "a" + 1


def main() -> None:
    s = Square(2.0)
    s.grow()
    print(s.area(), s.name, s.bad())
    k = Stack[int]()
    k.push(1)
    print(k.items)
    names = Names()
    names.append("b")
    print(list(names), "b" in names)


if __name__ == "__main__":
    main()
