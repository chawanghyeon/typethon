def lengths(*rows: list[int], more: int) -> int:
    return sum(len(row) for row in rows) + more


def main() -> None:
    row = [1, 2]
    print(lengths(row, [3], more=len(row)))
    print(lengths(row, row, more=1))
    print(row)


if __name__ == "__main__":
    main()
