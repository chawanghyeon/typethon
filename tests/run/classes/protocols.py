from dataclasses import dataclass
from typing import Protocol, Self

from typethon import inout


class Speaker(Protocol):
    name: str

    def speak(self) -> str: ...


class Counter(Protocol):
    def bump(self: inout[Self], by: int) -> None: ...

    @property
    def count(self) -> int: ...


@dataclass
class Dog:
    name: str
    tricks: list[str]

    def speak(self) -> str:
        return f"{self.name} woofs {len(self.tricks)} tricks"


@dataclass
class Robot:
    name: str
    log: str

    def speak(self) -> str:
        return self.log + "beep " + self.name


class Tally:
    def __init__(self) -> None:
        self.seen: list[int] = []

    def bump(self: inout[Self], by: int) -> None:
        self.seen.append(by)

    @property
    def count(self) -> int:
        return sum(self.seen)


class Plain:
    def __init__(self, start: int) -> None:
        self.n: int = start

    def bump(self: inout[Self], by: int) -> None:
        self.n += by

    @property
    def count(self) -> int:
        return self.n


class Cat(Speaker):
    def __init__(self, name: str) -> None:
        self.name: str = name

    def speak(self) -> str:
        return "meow " + self.name


def greet(s: Speaker) -> str:
    return s.name + ": " + s.speak()


def duet(a: Speaker, b: Speaker) -> str:
    return greet(a) + " & " + greet(b)


def push(c: inout[Counter], times: int) -> int:
    for i in range(times):
        c.bump(i)
    return c.count


def main() -> None:
    print(greet(Dog("rex", ["sit"])), greet(Robot("r2", "log:")), greet(Cat("tom")))
    print(duet(Dog("a", []), Robot("b", "")))
    t = Tally()
    p = Plain(10)
    print(push(t, 4), push(p, 3), t.seen)


if __name__ == "__main__":
    main()
