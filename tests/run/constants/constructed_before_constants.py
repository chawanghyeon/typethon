class Table:
    def __init__(self, rows: int) -> None:
        self.rows: int = rows
        self.cells: list[int] = zeros(rows * STEP)

    def width(self) -> int:
        return self.rows * COLUMN

    def shown(self) -> str:
        return ruled(self.width())


def zeros(count: int) -> list[int]:
    return [0] * count


STEP = 2
table = Table(3)
COLUMN = 7
RULES = ["-"]


def ruled(width: int) -> str:
    return RULES[0] * width


def main() -> None:
    print(table.cells, table.width(), table.shown())


if __name__ == "__main__":
    main()
