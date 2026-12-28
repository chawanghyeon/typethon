from collections import Counter
from dataclasses import dataclass
from typing import Literal

Mode = Literal["idle", "busy", "done"]


@dataclass
class State:
    mode: Mode
    steps: int = 0


@dataclass
class Point:
    x: int
    y: int


class Gauge:
    LIMIT = 5

    def __init__(self, heat: int) -> None:
        self.heat: int = heat


STATE = State("idle")


def finish() -> None:
    global STATE
    STATE.mode = "done"


def working(mode: Literal["idle", "busy"]) -> str:
    return f"working {mode}"


def past_reads(gauge: Gauge, points: list[Point]) -> None:
    counts = Counter("aab")
    if STATE.mode != "done":
        print(gauge.heat + gauge.LIMIT, counts["a"], len(points), points[0], f"{points}")
        print(max(gauge.heat, 4), sorted([3, 1, 2]))
        print(working(STATE.mode))


def past_loops(points: list[Point]) -> None:
    if STATE.mode != "done":
        for point in points:
            for n in range(point.x):
                print(n + point.y, STATE.steps)
        shown = [point.x for point in points if point.y > 0]
        print(shown, working(STATE.mode))


def main() -> None:
    points = [Point(1, 2), Point(2, 0)]
    past_reads(Gauge(3), points)
    past_loops(points)
    finish()
    past_loops(points)


if __name__ == "__main__":
    main()
