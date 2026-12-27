from math import floor, pow

import state


def area(side: float) -> float:
    return pow(side, 2)


def rooms(size: float) -> int:
    return floor(size / 10.0) + len(state.shown())
