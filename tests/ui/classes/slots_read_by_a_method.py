class Shape:
    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name: str = name

    def described(self) -> str:
        return ", ".join(self.__slots__)


class Box(Shape):
    __slots__ = ("width",)

    def __init__(self, width: int) -> None:
        super().__init__("box")
        self.width: int = width


def main() -> None:
    print(Box(2).described(), Shape("dot").described())


if __name__ == "__main__":
    main()
