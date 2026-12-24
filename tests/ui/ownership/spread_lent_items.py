def gathered(rows: list[list[int]]) -> list[list[int]]:
    first = rows[0]
    return [[1], *([first] if rows else [])]


def main() -> None:
    rows = [[2], [3]]
    print(gathered(rows), rows)


if __name__ == "__main__":
    main()
