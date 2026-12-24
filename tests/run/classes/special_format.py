from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class Quantity:
    value: float
    unit: str

    def __str__(self) -> str:
        return f"{self.value} {self.unit}"

    def __format__(self, spec: str) -> str:
        return f"{format(self.value, spec)} {self.unit}"


class Money:
    def __init__(self, cents: int) -> None:
        self.cents: int = cents

    def __format__(self, spec: str) -> str:
        print("format", repr(spec))
        if spec == "":
            return f"${self.cents / 100:.2f}"
        if spec.endswith("c"):
            return f"{self.cents:{spec[:-1]}}c"
        return f"${self.cents / 100:{spec}}"


class Shape(ABC):
    @abstractmethod
    def area(self) -> float: ...

    def __str__(self) -> str:
        return "shape"

    def __format__(self, spec: str) -> str:
        return f"area {self.area():{spec}}"


class Square(Shape):
    def __init__(self, side: float) -> None:
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side


class Circle(Shape):
    def __init__(self, r: float) -> None:
        self.r: float = r

    def area(self) -> float:
        return 3 * self.r * self.r

    def __format__(self, spec: str) -> str:
        return "circle " + super().__format__(spec)


@dataclass
class Plain:
    n: int


def made(cents: int) -> Money:
    print("made", cents)
    return Money(cents)


def main() -> None:
    q = Quantity(3.14159, "m")
    print(f"{q:.2f}", f"{q}", f"{q!s}", f"{q!r}", str(q), q)
    print(format(q, ".3f"), format(q), format(q, ""), "{:.1f} {}".format(q, q), "{0:>8.2f}|{0!s:>12}".format(q))
    print("%s" % q, "%s and %r" % (q, q), "%12s|" % q)
    width, places = 10, 1
    print(f"{q:{width}.{places}f}", "{:{}.{}f}".format(q, width, 2), "{q:{w}}".format(q=q, w=9))
    spec = "+.1f"
    print(format(q, spec), q.__format__("e"), [Quantity(1.0, "kg")])
    m = Money(12345)
    print(f"{m}", f"{m:8c}", f"{m:,.1f}", format(m, "c"))
    print("{} {:c} {}".format(made(1), made(2), made(3)))
    print(f"{Money(5)} {made(6):04c}")
    shapes: list[Shape] = [Square(2.0), Circle(1.0)]
    for shape in shapes:
        print(f"{shape:.1f}", f"{shape}", f"{shape!s}", format(shape, "6"))
    print(f"{Plain(3)}", f"{Plain(3)!s:>12}", format(Plain(4)))
    try:
        print(f"{q:s}")
    except ValueError as e:
        print(e)
    texts = [f"{x:.0f}" for x in [Quantity(9.0, "m"), Quantity(2.5, "s")]]
    print(texts, ", ".join(f"{x:5.1f}" for x in [Quantity(0.5, "h")]))


if __name__ == "__main__":
    main()
