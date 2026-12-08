class Box:
    def __init__(self, width: int) -> None:
        if width > 0:
            self.width = width
        self.height = 1


def main() -> None:
    b = Box(3)
    print(b.width, b.height)


if __name__ == "__main__":
    main()
