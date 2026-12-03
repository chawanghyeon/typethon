from __future__ import annotations

import math
from dataclasses import dataclass

from typethon import inout


@dataclass
class Point:
    x: float
    y: float


def scale(p: inout[Point], k: float) -> None:
    p.x *= k
    p.y = p.y * k


def norm(p: Point) -> float:
    return math.sqrt(p.x * p.x + p.y * p.y)


def bump(n: int) -> int:
    n += 1
    n = n * 2
    return n


def main() -> None:
    p = Point(3.0, 4.0)
    scale(p, 2.0)
    names: list[str] = []
    names.append("a")
    for n in names:
        print(n, len(n))
    for i in range(len(names)):
        print(i)
    print(norm(p) if p.x > 0.0 else 0.0, bump(3))


if __name__ == "__main__":
    main()
