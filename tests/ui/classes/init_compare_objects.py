class Box:
    def __init__(self, width: int) -> None:
        self.width = width


def main() -> None:
    print(Box(3) == Box(3))


if __name__ == "__main__":
    main()
