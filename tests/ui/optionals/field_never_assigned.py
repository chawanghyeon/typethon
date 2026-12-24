class Style:
    color: str | None
    width: int

    def __init__(self, width: int) -> None:
        self.width = width


def main() -> None:
    print(Style(3).width)


if __name__ == "__main__":
    main()
