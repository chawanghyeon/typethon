from dataclasses import dataclass


@dataclass
class Shape:
    n: int


@dataclass
class A(Shape):
    pass


@dataclass
class B(Shape):
    pass


@dataclass
class C(Shape):
    pass


def kind(s: Shape) -> str:
    if isinstance(s, (A, B)):
        return f"ab{s.n}"
    return "c"


def main() -> None:
    shapes: list[Shape] = [A(1), B(2), C(3)]
    for s in shapes:
        print(kind(s))
    x: str | None = "a"
    print(isinstance(x, (str, bytes)))
    print(False)


if __name__ == "__main__":
    main()
