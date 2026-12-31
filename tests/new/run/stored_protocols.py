from dataclasses import dataclass, field
from typing import Protocol, Self

from typethon import inout, own


class Part(Protocol):
    label: str
    weight: int

    def cost(self) -> int: ...

    def grow(self: inout[Self], by: int) -> None: ...


class Labelled(Protocol):
    label: str


@dataclass
class Bolt:
    weight: int
    label: str

    def cost(self) -> int:
        return self.weight * 2

    def grow(self: inout[Self], by: int) -> None:
        self.weight += by


@dataclass
class Plate:
    label: str
    holes: list[int] = field(default_factory=list)
    weight: int = 1

    def cost(self) -> int:
        return len(self.holes) + self.weight

    def grow(self: inout[Self], by: int) -> None:
        self.holes.append(by)


class Steel(Plate):
    def cost(self) -> int:
        return 100 + super().cost()

    def __del__(self) -> None:
        print("end of", self.label)


@dataclass
class Machine:
    main: Part
    spare: Part | None = None
    parts: list[Part] = field(default_factory=list)


def swapped(parts: inout[list[Part]]) -> None:
    parts[0], parts[1] = parts[1], parts[0]
    parts[0].label, parts[0].weight = parts[0].label + "!", parts[0].weight + 1


def fitted(machine: inout[Machine], part: own[Part]) -> int:
    machine.spare = part
    if machine.spare is None:
        return 0
    return machine.spare.cost()


def names(all: list[Labelled]) -> list[str]:
    return [one.label for one in all]


def main() -> None:
    parts: list[Part] = [Bolt(3, "m3"), Plate("base", [1, 2])]
    swapped(parts)
    print(parts)
    machine = Machine(Steel("frame", [7]), parts=parts)
    print(fitted(machine, Bolt(1, "m1")), fitted(machine, Steel("lid")))
    print(machine.main.cost(), machine.spare == machine.main, machine.parts[0] == Plate("base!", [1, 2], 2))
    machine.main = Bolt(9, "m9")
    print(machine.main.label, machine.main.weight, machine)
    print(names([Bolt(1, "x"), Steel("y")]))
    for part in machine.parts:
        match part:
            case Bolt(weight=w):
                print("bolt", w)
            case Plate(holes=h):
                print("plate", h)
    last = machine.parts.pop()
    print(last, isinstance(last, Plate), isinstance(last, Bolt))


if __name__ == "__main__":
    main()
