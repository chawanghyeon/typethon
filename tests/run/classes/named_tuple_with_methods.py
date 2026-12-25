from typing import NamedTuple, Self


class Pt(NamedTuple):
    """A point."""

    x: int
    y: int = 0

    def norm(self) -> float:
        return (self.x**2 + self.y**2) ** 0.5

    @property
    def flipped(self) -> "Pt":
        return Pt(self.y, self.x)

    @classmethod
    def parse(cls, text: str) -> Self:
        a, b = text.split(",")
        return cls(int(a), int(b))

    @staticmethod
    def zero() -> "Pt":
        return Pt(0)

    def moved(self, dx: int = 0, dy: int = 0) -> "Pt":
        return self._replace(x=self.x + dx, y=self.y + dy)

    def __str__(self) -> str:
        return f"<{self.x} {self.y}>"


class Plain(NamedTuple):
    names: list[str]

    def longest(self) -> str:
        return max(self.names, key=len)

    def total(self) -> int:
        return sum(len(n) for n in self.names)


def main() -> None:
    p = Pt.parse("3,4")
    print(p, f"{p}", str(p), [p], repr(p), p.norm(), p.flipped, p.flipped.y, Pt.zero(), p.moved(dy=2).moved(1))
    x, y = p
    print(x, y, p[0], len(p), p == Pt(3, 4), p < Pt(3, 5), sorted([p, Pt.zero()]))
    q = Plain(["a", "bcd"])
    print(q.longest(), q.total(), q)
    by = {p: p.norm() for p in [p, Pt.zero()]}
    print(by[Pt(3, 4)], [t.norm() for t in by])


if __name__ == "__main__":
    main()
