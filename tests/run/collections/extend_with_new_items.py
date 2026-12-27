from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import TypeVar

from typethon import inout

T = TypeVar("T")


@dataclass
class P:
    n: int


def made(n: int) -> list[P]:
    return [P(i) for i in range(n)]


def pour(xs: inout[list[T]], ys: list[T]) -> None:
    xs.extend(copy.deepcopy(ys))


def main() -> None:
    rows = [[1]]
    rows.extend([[2], [3, 4]])
    rows += [[len(rows)]]
    rows.extend([[row[0], 0] for row in rows])
    rows[1].append(9)
    ps = [P(7)]
    ps.extend(made(2))
    ps += made(1)
    ps.extend([])
    ps[1].n = 5
    ns = [1]
    pour(ns, [2, 3])
    print(rows, ps, ns)


if __name__ == "__main__":
    main()
