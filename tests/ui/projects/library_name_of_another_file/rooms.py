from math import ceil as up
from math import floor


def rooms(area: float) -> int:
    return floor(area / 10.0) + up(0.5)
