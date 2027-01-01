class Shape:
    def __init__(self, n: int) -> None:
        self.n: int = n


class Circle(Shape):
    pass


class Ring(Shape):
    pass


def made(n: int) -> Shape:
    print("made", n)
    return Circle(n) if n == 1 else Shape(n)


def one(n: int) -> Shape | str:
    print("one", n)
    return "a" if n == 2 else made(n)


def main() -> None:
    for n in range(3):
        print(isinstance(made(n), (Circle, Ring)))
        print(isinstance(one(n), Circle))
        print(isinstance(one(n), str))
        if isinstance(one(n), (Ring, Circle)) or isinstance(made(n), Circle):
            print("yes")


if __name__ == "__main__":
    main()
