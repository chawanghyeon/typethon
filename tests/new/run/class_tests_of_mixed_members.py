class Shape:
    def __init__(self, size: int) -> None:
        self.size: int = size


class Circle(Shape):
    pass


class Tree:
    def __init__(self, n: int) -> None:
        self.n: int = n


class Oak(Tree):
    pass


def both(value: Shape | Tree | str | int) -> list[bool]:
    return [
        isinstance(value, (Circle, Oak)),
        isinstance(value, (Oak, Circle, int)),
        isinstance(value, (str, Circle, Tree)),
        isinstance(value, (Circle, Oak, str, int)),
        isinstance(value, Oak),
    ]


def made(n: int) -> Shape | Tree | str:
    print("made", n)
    if n == 0:
        return Circle(1)
    if n == 1:
        return Oak(2)
    if n == 2:
        return Tree(2)
    return "x" * n


def kept(value: Shape | str | None) -> str:
    if isinstance(value, (Circle, str)):
        return "kept"
    if value is None:
        return "none"
    return str(value.size)


def main() -> None:
    print(both(Shape(1)), both(Circle(1)), both(Tree(1)), both(Oak(1)), both("a"), both(1))
    for n in range(4):
        print(isinstance(made(n), (Circle, Oak, str)))
        print(isinstance(made(n), (Oak, Shape)))
    print(kept(Shape(3)), kept(Circle(3)), kept("a"), kept(None))


if __name__ == "__main__":
    main()
