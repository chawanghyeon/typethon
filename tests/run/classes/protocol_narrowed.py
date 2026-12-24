from dataclasses import dataclass
from typing import Protocol


class Speaker(Protocol):
    def speak(self) -> str: ...


class Animal:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def describe(self) -> str:
        return "animal " + self.name


class Dog(Animal):
    def speak(self) -> str:
        return self.name + " woofs"


class Cat(Animal, Speaker):
    def __init__(self, name: str, lives: int) -> None:
        super().__init__(name)
        self.lives: int = lives

    def speak(self) -> str:
        return self.name + " meows"

    def describe(self) -> str:
        return f"cat {self.name} with {self.lives}"


@dataclass
class Robot:
    serial: int

    def speak(self) -> str:
        return f"beep {self.serial}"


def kinds(speakers: list[Speaker]) -> list[str]:
    out: list[str] = []
    for s in speakers:
        if isinstance(s, Robot):
            out.append(f"robot {s.serial}")
        elif isinstance(s, Animal):
            out.append(s.describe())
    return out


def place(s: Speaker) -> str:  # type: ignore
    match s:
        case Dog(name=n):
            return f"kennel of {n}"
        case Cat():
            return "sofa"
        case Robot(serial=k):
            return f"dock {k}"


def only_robots(s: Speaker) -> int:
    if not isinstance(s, Robot):
        raise TypeError("not a robot: " + s.speak())
    return s.serial


def main() -> None:
    speakers: list[Speaker] = [Dog("rex"), Cat("tom", 9), Robot(7)]
    print([s.speak() for s in speakers])
    print(kinds(speakers))
    print([place(s) for s in speakers], place(Robot(1)), place(Dog("fido")))
    maybe: Speaker | None = Robot(3)
    print(maybe is not None and isinstance(maybe, Robot))
    for s in speakers:
        try:
            print(only_robots(s))
        except TypeError as e:
            print("TypeError", e)


if __name__ == "__main__":
    main()
