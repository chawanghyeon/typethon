import copy
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Generic, Self, TypeVar

from typethon import borrow, inout, own

T = TypeVar("T")
U = TypeVar("U")
R = TypeVar("R", bound="Registry")


class Registry:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.seen: int = 0

    def first(self, items: list[T]) -> borrow[T]:
        return items[0]

    def last_two(self, items: list[T]) -> tuple[T, T]:
        return copy.deepcopy(self.first(items)), copy.deepcopy(items[-1])

    def count(self: inout[Self], items: Sequence[str]) -> int:
        self.seen += len(items)
        return self.seen

    def labeled(self, value: T, show: Callable[[T], str]) -> str:
        return f"{self.name}: {show(value)}"

    @staticmethod
    def pick(a: T, b: T, left: bool) -> borrow[T]:
        return a if left else b


class Audit(Registry):
    def __init__(self) -> None:
        self.name: str = "audit"
        self.seen: int = 0


@dataclass
class Box(Generic[T]):
    value: T

    def map(self, f: Callable[[T], U]) -> "Box[U]":
        return Box(f(self.value))

    def paired(self, other: own[U]) -> tuple[T, U]:
        return copy.deepcopy(self.value), other


def first_name(r: R, names: list[str]) -> str:
    return r.first(names) + "/" + r.name


def shout(text: str) -> str:
    return text.upper() + "!"


def double(n: int) -> str:
    return str(n * 2)


def main() -> None:
    r = Registry("main")
    print(r.first([3, 4]), r.first(["a", "b"]))
    print(r.last_two([1.5, 2.5, 3.5]))
    print(r.count(["x", "y"]), r.count(("z",)))
    print(r.labeled(7, double), r.labeled("hi", shout))
    print(Registry.pick(1, 2, True), Registry.pick("l", "r", False))
    a = Audit()
    print(a.first([True, False]), a.count(["q"]))
    print(first_name(r, ["x"]), first_name(a, ["y"]))
    b = Box(21)
    print(b.map(double), b.map(double).map(shout), b.map(lambda n: n > 20))
    print(b.paired("x"), Box("y").paired([1, 2]))


if __name__ == "__main__":
    main()
