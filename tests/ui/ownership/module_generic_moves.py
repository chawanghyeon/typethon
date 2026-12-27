from typing import Generic, Protocol, TypeVar

from typethon import borrow

T = TypeVar("T")


class Named(Protocol):
    def name(self) -> str: ...


class Dog:
    def name(self) -> str:
        return "dog"


class Shelf(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def last(self) -> T:
        return self.items[-1]


def first(xs: list[T]) -> T:
    return xs[0]


def heads(rows: list[list[int]]) -> int:
    return first(rows)[0] + first([1])


def called(x: Named) -> str:
    return x.name()
