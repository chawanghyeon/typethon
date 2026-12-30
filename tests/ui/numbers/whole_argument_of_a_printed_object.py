from dataclasses import dataclass


@dataclass
class Usher:
    name: str
    most: float


@dataclass
class Shift:
    usher: Usher
    pay: float


class Scale:
    def __init__(self, step: float) -> None:
        self.step: float = step

    def __repr__(self) -> str:
        return f"Scale({self.step})"


@dataclass
class Tank:
    litres: float

    def left(self, used: float) -> float:
        return self.litres - used


def shown(size: float) -> None:
    print("size", size)


def halved(size: float) -> float:
    return size / 2


def main() -> None:
    n = 3
    ushers = [Usher("a", 8), Usher("b", n)]
    print(ushers)
    shift = Shift(Usher("c", 1.5), 4)
    print(f"{shift.pay:.2f}")
    print(Scale(2))
    tank = Tank(9)
    print(f"{tank.left(2.5):.1f}")
    shown(5)
    print(halved(7))


if __name__ == "__main__":
    main()
