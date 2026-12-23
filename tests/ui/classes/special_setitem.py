class Row:
    def __init__(self) -> None:
        self.n: int = 1

    def __getitem__(self, index: int) -> int:
        return index


def main() -> None:
    row = Row()
    row[0] = 1
    print(row[0:1])


if __name__ == "__main__":
    main()
