from dataclasses import dataclass


@dataclass
class Circle:
    r: int
    w: int


@dataclass
class Square:
    w: str


def show(x: Circle | Square, radii: list[int]) -> None:
    for r in radii:
        print(r)
    match x:
        case Circle(r, w) if r > 10:
            print(w)
        case Square(w):
            print(w)
        case _:
            pass


def main() -> None:
    show(Square("a"), [1])


if __name__ == "__main__":
    main()
