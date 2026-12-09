from enum import Enum

__all__ = ["paint"]


class Color(Enum):
    RED = 1


def paint(c: Color) -> int:
    return c.value
