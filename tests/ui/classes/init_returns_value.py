class Box:
    def __init__(self, width: int) -> None:
        self.width = width
        return width


def main() -> None:
    print(Box(3).width)


if __name__ == "__main__":
    main()
