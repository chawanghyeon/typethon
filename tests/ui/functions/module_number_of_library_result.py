import math
from datetime import date, timedelta


class Line:
    def __init__(self, budget: float) -> None:
        self.budget = budget

    def over(self, rate, months):
        return self.budget * rate > 10.5 and months > 3


def side(count):
    return math.isqrt(count)


def longer(side, count: int):
    chosen = side or math.isqrt(count)
    return chosen


def due(start=None, days: int = 3):
    start = start or date.fromisoformat("2026-01-30")
    return start + timedelta(days=days)


class Odds:
    def __init__(self, chances: dict[int, int]) -> None:
        self.chances = dict(chances)

    def __add__(self, other):
        return self.combine(other)

    def combine(self, other):
        out: dict[int, int] = {}
        for a, x in self.chances.items():
            for b, y in other.chances.items():
                out[a + b] = out.get(a + b, 0) + x * y
        return Odds(out)
