def turned() -> str:
    k, name, n = 1, "ab", 5

    def next_one() -> None:
        nonlocal k, name, n
        k, name, n = n, name * 2, k

    next_one()
    next_one()
    next_one()
    return f"{k} {name} {n}"


def drained(rows: list[list[int]]) -> list[int]:
    kept, held = [0], [1]

    def pour(row: list[int]) -> None:
        nonlocal kept, held
        kept, held = [*kept, *row], [len(row)]

    for row in rows:
        pour(row)
    return kept + held


def main() -> None:
    print(turned())
    print(drained([[1, 2], [3]]))


if __name__ == "__main__":
    main()
