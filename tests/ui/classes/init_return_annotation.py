class Box:
    def __init__(self, width: int) -> int:
        self.width = width


def main() -> None:
    print(Box(3).width)


if __name__ == "__main__":
    main()
