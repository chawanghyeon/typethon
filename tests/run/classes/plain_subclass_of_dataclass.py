from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Animal:
    name: str
    legs: int = 4


class Dog(Animal):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.tricks: list[str] = []

    def learn(self) -> str:
        return f"{self.name} has {len(self.tricks)} tricks on {self.legs} legs"


@dataclass(order=True)
class Version:
    major: int
    minor: int


class Release(Version):
    def __init__(self, text: str) -> None:
        major, minor = text.split(".")
        super().__init__(int(major), int(minor))
        self.text: str = text


class Puppy(Dog):
    def __init__(self, name: str, weeks: int) -> None:
        super().__init__(name)
        self.weeks: int = weeks


@dataclass
class Event:
    at: int
    name: str


class Click(Event):
    def __init__(self, at: int, x: int, y: int) -> None:
        super().__init__(at, "click")
        self.x: int = x
        self.y: int = y


class Key(Event):
    def __init__(self, at: int, code: str) -> None:
        super().__init__(at, f"key-{code}")
        self.code: str = code


def told(event: Event) -> str:
    match event:
        case Click(at, name) if at > 10:
            return f"late {name} at {at}"
        case Click(at, _, x=0, y=y):
            return f"edge click {at} {y}"
        case Click(x=x, y=y):
            return f"click {x},{y}"
        case Key(at, name, code="q"):
            return f"quit by {name} at {at}"
        case Event(at, name):
            return f"{name}@{at}"


def main() -> None:
    rex, other = Dog("rex"), Dog("rex")
    other.tricks.append("sit")
    print(rex.learn())
    print(rex)
    print(f"{rex!r} and {other}")
    print(rex == other, rex != Dog("bo"))
    print([Dog("a"), Dog("b")], Puppy("c", 3), Puppy("c", 3) == Puppy("c", 4))
    first, second = Release("1.10"), Release("1.9")
    print(first, second, first == second, first == Release("1.10"))
    pets: list[Animal] = [Animal("rex"), rex, Puppy("rex", 2)]
    print(pets, pets[0] == pets[1], pets[1] == pets[1])
    events: list[Event] = [Click(3, 0, 9), Click(4, 5, 6), Click(12, 1, 1), Key(5, "q"), Key(6, "w"), Event(7, "tick")]
    for event in events:
        print(told(event))


if __name__ == "__main__":
    main()
