import csv
import sys
from collections.abc import Iterable
from datetime import date

from third import joined


class Box:
    def __init__(self, cells: list[list[int]]) -> None:
        self.widths: list[int] = self.__widths(cells)
        self.count: int = len(cells)

    @staticmethod
    def __widths(cells: list[list[int]]) -> list[int]:
        return [len(row) for row in cells]


def days() -> int:
    out = csv.writer(sys.stdout)
    out.writerow(["x", "y"])
    return date(2024, 1, 2).day


def spans(xs: Iterable[str]) -> str:
    return joined(xs)
