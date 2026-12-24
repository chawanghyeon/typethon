import copy
from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int
    label: str | None = None


class Counter:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.count: int = 0
        self.sizes: tuple[int, ...] = (1, 2)

    def add(self) -> int:
        return self.count + 1


@dataclass
class Shape:
    name: str

    def area(self) -> float:
        return 0.0


@dataclass
class Square(Shape):
    side: float

    def area(self) -> float:
        return self.side * self.side


def containers() -> None:
    xs = [3, 1, 2]
    ys = copy.copy(xs)
    ys.append(4)
    print(xs, ys, copy.copy(xs[1:]))
    ages = {"ann": 31}
    more = copy.copy(ages)
    more["bob"] = 27
    print(ages, more)
    seen = {1, 2}
    other = copy.copy(seen)
    other.discard(1)
    print(seen, other)
    pairs = copy.copy([(1, "a"), (2, "b")])
    pairs.pop()
    print(pairs)


def objects() -> None:
    p = Point(1, 2)
    q = copy.copy(p)
    q.x = 10
    q.label = "moved"
    print(p, q, p == q)
    c = Counter("clicks")
    d = copy.copy(c)
    d.count += 5
    print(c.count, d.count, d.name, d.sizes, c.add(), d.add())
    shapes: list[Shape] = [Shape("none"), Square("one", 2.0)]
    twin = copy.copy(shapes[1])
    twin.name = "two"
    print(shapes, twin, twin.area())


def main() -> None:
    containers()
    objects()


if __name__ == "__main__":
    main()
