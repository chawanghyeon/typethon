from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Part:
    n: int


@dataclass
class Whole:
    part: Part
    rows: list[int]

    def grow(self: inout[Self], by: int) -> None:
        self.part.n += by


def grown(part: inout[Part]) -> None:
    part.n += 1


def made(n: int) -> Whole:
    return Whole(Part(n), [n])
