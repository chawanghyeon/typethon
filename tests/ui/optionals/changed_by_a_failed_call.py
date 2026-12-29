class Doc:
    def __init__(self) -> None:
        self.x: int | None = None

    def clear(self, y) -> None:
        self.x = None

    def run(self) -> None:
        if self.x is None:
            self.x = 5
        assert self.x is not None
        self.clear(4)
        if self.x is None:
            print("cleared")
        print(self.x)


def main() -> None:
    Doc().run()


if __name__ == "__main__":
    main()
