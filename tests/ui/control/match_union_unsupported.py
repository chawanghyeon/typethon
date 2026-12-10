from dataclasses import dataclass


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    r: int


def subclass(v: Shape | int) -> str:
    match v:
        case Circle(r=r):
            return f"circle {r}"
        case _:
            return "other"


def item(p: tuple[int | str, int]) -> str:
    match p:
        case (int(n), m):
            return f"{n} {m}"
        case _:
            return "other"


def main() -> None:
    print(subclass(Circle("c", 1)), item((1, 2)))


if __name__ == "__main__":
    main()
