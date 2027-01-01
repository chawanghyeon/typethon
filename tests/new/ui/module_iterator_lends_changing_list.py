from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Point:
    x: int


POINTS: list[Point] = [Point(1)]


def clear() -> None:
    global POINTS
    POINTS.clear()


def sides() -> Iterator[int]:
    for point in POINTS:
        yield point.x
        yield -point.x
