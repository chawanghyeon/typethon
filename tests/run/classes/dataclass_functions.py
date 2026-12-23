from dataclasses import astuple, dataclass, fields, is_dataclass, replace
from enum import Enum


class Color(Enum):
    RED = 1
    BLUE = 2


@dataclass
class Point:
    x: int
    y: int
    label: str = "p"


@dataclass(frozen=True)
class Tagged:
    color: Color
    note: str | None = None
    scale: float = 1.0


@dataclass
class Bag:
    items: list[int]
    name: str


class Plain:
    def __init__(self, n: int) -> None:
        self.n: int = n


@dataclass(order=True)
class Version:
    major: int
    minor: int
    tag: str = ""


def main() -> None:
    p = Point(1, 2)
    q = replace(p, x=10)
    r = replace(q, y=5, label="z")
    print(p, q, r, astuple(q))
    t = Tagged(Color.RED)
    u = replace(t, note="n")
    print(u, astuple(t), is_dataclass(t), is_dataclass(Point), is_dataclass(Plain(1)), is_dataclass(Plain))
    print([f.name for f in fields(p)], [f.name for f in fields(Tagged)], len(fields(p)))
    b = Bag([1, 2], "b")
    c = replace(b, items=[3], name="c")
    print(b, c, is_dataclass(b))
    low, high = Version(1, 2), Version(1, 10)
    print(low < high, low <= high, low > high, low >= high, low == high, low <= Version(1, 2), low >= Version(1, 2))
    print(Version(1, 2, "a") < Version(1, 2, "b"), Version(0, 99) < low, low < low, low != high)


if __name__ == "__main__":
    main()
