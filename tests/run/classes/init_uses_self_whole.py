def show(b: "Box") -> None:
    print(b.width)


class Box:
    def __init__(self, width: int) -> None:
        self.width: int = width
        show(self)


def main() -> None:
    print(Box(3).width)


if __name__ == "__main__":
    main()
