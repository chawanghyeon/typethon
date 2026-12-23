from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Final

LIMIT = 3


@dataclass
class Shape:
    name: str
    SIDES = 0
    LABEL: ClassVar[str] = "shape"
    PAIR = (1, 2)
    TAGS: ClassVar[tuple[str, ...]] = ("flat", "closed")
    BIG = LIMIT * 2
    BIGGER = BIG + 1
    RATIO: ClassVar[float] = 1.5
    FLAT = True

    def describe(self) -> str:
        return f"{self.name} {self.SIDES} {self.LABEL} {Shape.PAIR} {self.BIGGER} {self.TAGS}"

    @classmethod
    def make(cls, name: str) -> Shape:
        print(cls.SIDES, cls.LABEL, cls.TAGS)
        return cls(name)

    @staticmethod
    def corners() -> int:
        return Shape.SIDES + LIMIT


@dataclass
class Tri(Shape):
    SIDES = 3
    LABEL: ClassVar[str] = "tri"
    TAGS = ("pointy",)


@dataclass
class Equilateral(Tri):
    RATIO = 1.0


class Plain:
    MAX: Final = 10
    TAG = "plain"

    def __init__(self, n: int) -> None:
        self.n: int = n
        self.cap: int = self.MAX * 2

    def room(self) -> int:
        return self.MAX - self.n


class Quick(Plain):
    TAG = "quick"


@dataclass
class Config:
    retries: int = 2
    delay = 5
    name: ClassVar[str] = "cfg"

    def pause(self) -> int:
        return self.delay * self.retries


def total(shapes: list[Shape]) -> int:
    t = 0
    for s in shapes:
        t += s.SIDES
    return t


def main() -> None:
    xs: list[Shape] = [Shape("s"), Tri("t"), Equilateral("e")]
    print(total(xs))
    for s in xs:
        print(s.describe(), s.LABEL, s.RATIO, s.FLAT)
    print(Tri.SIDES, Shape.SIDES, Tri.LABEL, Tri.PAIR, Shape.RATIO, Equilateral.RATIO, Equilateral.TAGS)
    Tri.make("z")
    Shape.make("y")
    Equilateral.make("x")
    p = Plain(3)
    q: Plain = Quick(4)
    print(p.room(), Plain.MAX, p.TAG, Plain.TAG, q.TAG, Quick.TAG, p.cap, Quick(1).cap)
    print(Shape.corners(), Tri.corners())
    for k in range(Plain.MAX // 5):
        print(k, "x" * Shape.SIDES, Tri.TAGS[0])
    print([Tri.SIDES + i for i in range(LIMIT)], Plain.TAG.upper(), len(Shape.TAGS))
    cfg = Config(retries=4)
    print(cfg, cfg.retries, cfg.delay, Config.delay, cfg.pause(), Config().retries, Config.name)
    label = Tri.LABEL
    label += "!"
    names: list[str] = [Shape.LABEL, xs[1].LABEL]
    names.append(Tri.TAGS[0])
    tags = Shape.TAGS
    table = {Tri.LABEL: Tri.SIDES, xs[0].LABEL: xs[0].SIDES}
    print(label, names, tags, Shape.LABEL, table, xs[2].TAGS)


if __name__ == "__main__":
    main()
