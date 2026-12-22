class Bag:
    def __init__(self) -> None:
        self.n = 1

    def __hash__(self) -> int:
        return 1

    def __iter__(self) -> int:
        return 1


def main() -> None:
    print(Bag().n)


if __name__ == "__main__":
    main()
