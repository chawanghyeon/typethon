class Bag:
    def __init__(self) -> None:
        self.n: int = 3

    def __iter__(self) -> int:
        return self.n


def main() -> None:
    bag = Bag()
    for item in bag:
        print(item)


if __name__ == "__main__":
    main()
