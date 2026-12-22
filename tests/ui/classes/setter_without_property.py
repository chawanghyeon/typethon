class Box:
    def __init__(self) -> None:
        self.v = 0

    @size.setter
    def size(self, value: int) -> None:
        self.v = value


def main() -> None:
    print(Box().v)


if __name__ == "__main__":
    main()
