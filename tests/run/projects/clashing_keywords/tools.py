from dataclasses import dataclass
from typing import Generic, NamedTuple, TypeVar

from typethon import own

T = TypeVar("T")


@dataclass
class Point:
    x: int
    y: int = 0


class Pair(NamedTuple):
    a: int
    b: int = 0


class Machine:
    def __init__(self, name: str, **context: int) -> None:
        self.name: str = name
        self.context: dict[str, int] = context

    def send(self, event: str, **data: int) -> str:
        return f"{self.name} {event} {data} {self.context}"


class Tagged(Generic[T]):
    def __init__(self, item: own[T], **marks: int) -> None:
        self.item: T = item
        self.marks: dict[str, int] = marks


def label(text: str, size: int = 1, **more: int) -> str:
    return f"{text} {size} {more}"


def tags(text: str, **more: int) -> str:
    return f"{text} {more}"
