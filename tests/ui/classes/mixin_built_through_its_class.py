class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    @classmethod
    def plain(cls) -> "Shape":
        return cls("plain")

    def described(self) -> str:
        return f"{self.name} with {self.corners()} corners"


class Square(Shape):
    def corners(self) -> int:
        return 4


class Greeting:
    def text(self) -> str:
        return "hello " + self.whom()


class Named(Greeting):
    def whom(self) -> str:
        return "ann"


class Step:
    def told(self) -> str:
        return "step " + self.kind()


class Jump(Step):
    def kind(self) -> str:
        return "jump"


def total(steps: list[Step]) -> int:
    return len(steps)


Make = Greeting


def main() -> None:
    print(Square("square").described(), Shape.plain().name)
    kept = [Make()]
    print(Named().text(), len(kept))
    print(Jump().told(), total([Jump()]))


if __name__ == "__main__":
    main()
