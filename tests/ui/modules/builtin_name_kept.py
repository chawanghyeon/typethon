from dataclasses import dataclass


@dataclass
class Row:
    cells: list[int]


def list(row: Row) -> int:
    return len(row.cells)


def main() -> None:
    row = Row([1, 2])
    print(list(row), f"{list(row)}")


if __name__ == "__main__":
    main()
