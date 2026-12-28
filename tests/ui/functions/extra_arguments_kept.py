class Table:
    def __init__(self, *rows: list[int]) -> None:
        self.rows: tuple[list[int], ...] = rows

    def show(self) -> str:
        return f"{len(self.rows)} {self.rows}"


def main() -> None:
    table = Table([1, 2], [3])
    print(table.show())


if __name__ == "__main__":
    main()
