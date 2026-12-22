from dataclasses import dataclass

LIMIT = 10


@dataclass
class Box:
    w: int
    h: int


def area(box: Box) -> int:
    return box.w * box.h
