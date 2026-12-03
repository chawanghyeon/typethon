from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass
class Body:
    x: float
    vx: float
    name: str


def push_zero(row: inout[list[int]]) -> None:
    row.append(0)


def main() -> None:
    bodies = [Body(0.0, 1.5, "a"), Body(1.0, -0.5, "b")]
    for step in range(3):
        for p in bodies:
            p.x += p.vx
            p.name += "."
    print(bodies[0].x, bodies[1].x, bodies[0].name)
    rows = [[1], [2, 3]]
    for row in rows:
        row.append(len(row))
        push_zero(row)
    print(rows)


if __name__ == "__main__":
    main()
