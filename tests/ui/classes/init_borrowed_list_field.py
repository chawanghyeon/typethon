class Bag:
    def __init__(self, items: list[int]) -> None:
        self.items = items


def main() -> None:
    print(len(Bag([1, 2]).items))


if __name__ == "__main__":
    main()
