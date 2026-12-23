from typethon import own


class Row:
    def __init__(self, cells: own[list[int]]) -> None:
        self.cells: list[int] = cells

    def __contains__(self, value: int) -> bool:
        return value in self.cells

    def __getitem__(self, index: int) -> int:
        return self.cells[index]

    def __len__(self) -> int:
        return len(self.cells)


class Scale:
    def __init__(self, by: int) -> None:
        self.by: int = by

    def __call__(self, x: int) -> int:
        return x * self.by


def main() -> None:
    row = Row([3, 4, 5])
    print(4 in row, 9 in row, 9 not in row, row[0], row[-1], len(row))
    double = Scale(2)
    print(double(21))
    try:
        print(row[7])
    except IndexError as err:
        print("caught", err)


if __name__ == "__main__":
    main()
