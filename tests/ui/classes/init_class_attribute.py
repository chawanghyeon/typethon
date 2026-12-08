class Box:
    count: int = 0

    def __init__(self, width: int) -> None:
        self.width = width


def main() -> None:
    print(Box(3).width)


if __name__ == "__main__":
    main()
