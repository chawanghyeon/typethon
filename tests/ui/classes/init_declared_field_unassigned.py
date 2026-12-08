class Box:
    width: int
    height: int

    def __init__(self, width: int) -> None:
        self.width = width


def main() -> None:
    print(Box(3).width)


if __name__ == "__main__":
    main()
