from datetime import date, datetime

time = 3
length = time
Cell = str | date | None
When = date
Row = list[Cell]


def shown(cell: Cell) -> str:
    if cell is None:
        return "-"
    return cell if isinstance(cell, str) else cell.isoformat()


def later(day: When) -> When:
    return day.replace(year=day.year + 1)


def main() -> None:
    row: Row = ["a", date(2026, 1, 2), None]
    print([shown(cell) for cell in row], later(date(2025, 3, 4)), length)
    print(datetime(2026, 1, 1).date() == row[1])


if __name__ == "__main__":
    main()
