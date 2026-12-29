class Table:
    def __init__(self, text: str) -> None:
        rows = [line.split(",") for line in text.splitlines()]
        self.width: int = len(rows[0])
        self.rows: list[list[str]] = rows[1:]
        for number, row in enumerate(self.rows, 2):
            if len(row) != self.width:
                raise ValueError(f"row {number}")


def main() -> None:
    print(Table("a,b\n1,2\n3,4").rows)


if __name__ == "__main__":
    main()
