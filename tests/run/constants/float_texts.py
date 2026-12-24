import math
from dataclasses import dataclass, field
from typing import NamedTuple

LOW = float("-inf")
HIGH: float = float("inf")
BELOW = -float("inf")
NOTHING = float("nan")
HALF = float(" 5e-1 ")
LIMITS = [float("-Infinity"), 0.0, float("inf")]


@dataclass
class Range:
    low: float = float("-inf")
    high: float = field(default=float("inf"))
    step: float = math.inf


class Pair(NamedTuple):
    left: float
    right: float = float("inf")


class Best:
    start = float("inf")

    def __init__(self) -> None:
        self.value: float = self.start


def smallest(xs: list[float], start: float = float("inf"), *, floor: float = float("-inf")) -> float:
    found = start
    for x in xs:
        if floor < x < found:
            found = x
    return found


def is_missing(x: float = float("nan")) -> bool:
    return math.isnan(x)


def main() -> None:
    print(LOW, HIGH, BELOW, NOTHING, HALF, LIMITS)
    print(Range(), Range(0.0), Pair(1.0), Best().value)
    print(smallest([]), smallest([3.0, -2.0]), smallest([3.0, -2.0], floor=0.0), smallest([3.0], 1.0))
    print(is_missing(), is_missing(1.0), LOW == BELOW, NOTHING == NOTHING)
    try:
        print(float("x"))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
