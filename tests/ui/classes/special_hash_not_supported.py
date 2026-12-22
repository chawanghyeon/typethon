class Key:
    def __init__(self, n: int) -> None:
        self.n = n

    def __hash__(self) -> int:
        return self.n


def main() -> None:
    print(Key(1).__hash__())


if __name__ == "__main__":
    main()
