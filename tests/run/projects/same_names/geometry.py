from dataclasses import dataclass
from typing import NewType

LIMIT = 10
Key = NewType("Key", int)


@dataclass
class Box:
    w: int
    h: int


def area(box: Box) -> int:
    return box.w * box.h
