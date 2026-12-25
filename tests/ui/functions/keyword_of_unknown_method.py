class Reader:
    def __init__(self) -> None:
        self.name: str = "r"


def main() -> None:
    print(Reader().read(size=3))


if __name__ == "__main__":
    main()
