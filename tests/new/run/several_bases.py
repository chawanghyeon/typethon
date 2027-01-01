from abc import ABC, abstractmethod
from dataclasses import dataclass

from typethon import inout


class Counted:
    def __init__(self, start: int) -> None:
        self.count: int = start
        self.notes: list[str] = ["made"]

    def add(self: inout["Counted"], n: int) -> None:
        self.count += n
        self.notes.append(f"+{n}")

    def shown(self) -> str:
        return f"counted {self.count}"


class Named:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.tags: list[str] = []

    def shown(self) -> str:
        return f"named {self.name}"

    def tag(self: inout["Named"], text: str) -> None:
        self.tags.append(text + self.name)


class Both(Named, Counted):
    def __init__(self, name: str, start: int) -> None:
        Named.__init__(self, name)
        Counted.__init__(self, start)
        self.extra: list[int] = [start, start]

    def shown(self) -> str:
        return super().shown() + " " + str(self.count)


class More(Both):
    def shown(self) -> str:
        return "more " + super().shown()


def bump(c: inout[Counted]) -> str:
    c.add(5)
    c.count *= 2
    c.notes.append("bumped")
    return f"{c.count} {c.notes} {c.shown()}"


def label(n: Named) -> str:
    return f"{n.name} {n.tags} {n.shown()}"


def kind(c: Counted) -> str:
    if isinstance(c, Named):
        return "both"
    if isinstance(c, Both):
        return "never"
    return "alone"


class Draws(ABC):
    @abstractmethod
    def draw(self) -> str: ...

    def twice(self) -> str:
        return self.draw() + self.draw()


class Moves(ABC):
    @abstractmethod
    def move(self: inout["Moves"], by: int) -> None: ...


class Dot(Draws, Moves):
    def __init__(self) -> None:
        self.at: int = 0

    def draw(self) -> str:
        return f"({self.at})"

    def move(self: inout["Dot"], by: int) -> None:
        self.at += by


def moved(things: inout[list[Moves]]) -> None:
    for thing in things:
        thing.move(3)


def drawn(thing: Draws) -> str:
    return thing.twice()


@dataclass
class Left:
    a: int = 1
    b: str = "b"


@dataclass
class Right:
    c: float = 1.5
    b: str = "right"


@dataclass
class Joined(Left, Right):
    d: int = 4


def right(r: Right) -> str:
    return f"{r.c} {r.b}"


def main() -> None:
    both = Both("x", 1)
    print(bump(both), label(both), both.extra)
    both.tag("t")
    print(label(both), kind(both), kind(Counted(3)), kind(More("m", 9)))
    all: list[Counted] = [Counted(1), both, More("z", 4)]
    for one in all:
        print(one.shown(), one.count, one.notes)
    named: list[Named] = [Named("only"), More("y", 7)]
    print([label(one) for one in named], [isinstance(one, Counted) for one in named])
    dot = Dot()
    things: list[Moves] = [Dot(), Dot()]
    moved(things)
    moved(things)
    dot.move(1)
    print(drawn(dot), len(things))
    joined = Joined(a=7)
    print(joined, right(joined), right(Right()), joined == Joined(1.5, "b", 7, 4))


if __name__ == "__main__":
    main()
