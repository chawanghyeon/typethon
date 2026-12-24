class Base:
    __slots__ = ("x",)

    def __init__(self, x: int) -> None:
        self.x: int = x


class Wide(Base):
    __slots__ = (
        "y",
        "z",
    )

    def __init__(self, x: int, y: int) -> None:
        super().__init__(x)
        self.y: int = y
        self.z: int = x + y


def main() -> None:
    w = Wide(1, 2)
    print(w.x, w.y, w.z)


if __name__ == "__main__":
    main()
