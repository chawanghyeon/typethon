from enum import Enum


class Mode(Enum):
    fast = 1
    slow = 2


fast = Mode["fast"]
