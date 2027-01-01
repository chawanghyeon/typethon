from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from typethon import inout, own


class Shape(ABC):
    """Something with an area."""

    def __init__(self, name: str) -> None:
        self.name: str = name
        self.marks: list[int] = []

    @abstractmethod
    def area(self) -> float: ...

    @property
    @abstractmethod
    def sides(self) -> int: ...

    def told(self) -> str:
        return f"{self.name} {self.area()} {self.sides}"

    def mark(self: inout["Shape"], n: int) -> None:
        self.marks.append(n)


class Circle(Shape):
    def __init__(self, r: float) -> None:
        super().__init__("circle")
        self.r: float = r

    def area(self) -> float:
        return 3.0 * self.r * self.r

    @property
    def sides(self) -> int:
        return 0


class Box(Shape):
    def __init__(self, w: float, h: float, name: str = "box") -> None:
        super().__init__(name)
        self.w: float = w
        self.h: float = h

    def area(self) -> float:
        return self.w * self.h

    @property
    def sides(self) -> int:
        return 4


class Square(Box):
    def __init__(self, w: float) -> None:
        super().__init__(w, w, "square")

    def told(self) -> str:
        return "a " + super().told()

    def grown(self, by: float) -> "Square":
        return Square(self.w + by)


@dataclass
class Event:
    at: int
    who: str = "nobody"


@dataclass
class Click(Event):
    x: int = 0


@dataclass
class Key(Event):
    code: str = "a"


def made(kind: str, n: float) -> Shape:
    if kind == "circle":
        return Circle(n)
    if kind == "square":
        return Square(n)
    return Box(n, n + 1.0)


def total(shapes: list[Shape]) -> float:
    return sum((one.area() for one in shapes), 0.0)


def kind_of(shape: Shape) -> str:
    match shape:
        case Square():
            return f"square {shape.w}"
        case Box():
            return f"box {shape.w} {shape.h}"
        case Circle():
            return f"circle {shape.r}"


def stretched(box: inout[Box]) -> None:
    box.w *= 2.0


def area_of(box: Box) -> float:
    return box.area()


def marked(shape: inout[Shape], n: int) -> None:
    shape.mark(n)


def kept(shape: own[Shape]) -> Shape:
    shape.name += "!"
    return shape


def each(names: list[str]) -> Iterator[Shape]:
    for at, name in enumerate(names):
        yield made(name, float(at + 1))


def maybe(n: int) -> Square | None:
    return Square(float(n)) if n > 0 else None


def by_name(shapes: list[Shape]) -> dict[str, Shape]:
    return {shape.name: made("circle", shape.area()) for shape in shapes}


def told_by(shape: Shape, how: Callable[[Shape], str]) -> str:
    return how(shape)


def events(n: int) -> list[Event]:
    out: list[Event] = [Event(n)]
    out.append(Click(n + 1, "me", 7))
    out.append(Key(n + 2))
    return out


def seen(event: Event) -> str:
    if isinstance(event, Click):
        return f"click {event.x}"
    return repr(event)
