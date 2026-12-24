class Computed:
    def __init__(self) -> None:
        self.base: int = 2
        doubled = self.double()
        self.total: int = doubled + 1

    def double(self) -> int:
        return self.base * 2


def main() -> None:
    print(Computed().total)


if __name__ == "__main__":
    main()
