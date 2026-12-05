def grow(rows: list[list[int]]) -> None:
    row = rows[0]
    row.append(3)


def main() -> None:
    grow([[1]])


if __name__ == "__main__":
    main()
