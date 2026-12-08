from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Rect:
    w: int
    h: int

    @property
    def area(self) -> int:
        return self.w * self.h

    @property
    def label(self) -> str:
        return f"{self.w}x{self.h}"

    @staticmethod
    def unit() -> int:
        return 1

    @staticmethod
    def scaled(n: int, factor: int = 2) -> int:
        return n * factor

    @classmethod
    def square(cls, side: int) -> Rect:
        return cls(side, cls.scaled(side, factor=1))

    def grown(self) -> Rect:
        return Rect.square(self.area + self.unit())

    def bigger_than(self, other: Rect) -> bool:
        return self.area > other.area


def main() -> None:
    r = Rect(2, 3)
    print(r.area, r.label, Rect.unit(), r.unit(), Rect.scaled(4), r.scaled(4, 3))
    s = Rect.square(5)
    print(s, s.area, s.grown(), s.bigger_than(r), r.bigger_than(s))
    rects = [Rect(1, 1), Rect(4, 2), Rect(3, 3)]
    print(max(rects, key=lambda x: x.area).label, sum(x.area for x in rects), sorted(x.area for x in rects))


if __name__ == "__main__":
    main()
