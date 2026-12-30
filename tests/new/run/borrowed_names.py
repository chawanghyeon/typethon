def oldest(rows: list[list[int]]) -> int:
    best = None
    for row in rows:
        if best is None or len(row) > len(best):
            best = row
    return 0 if best is None else len(best)


def pick(rows: list[list[int]], flag: bool) -> int:
    chosen = [1, 2, 3, 4, 5, 6, 7]
    if flag:
        chosen = rows[0]
    return len(chosen)


def main() -> None:
    rows = [[1], [2, 3], []]
    print(oldest(rows), pick(rows, True), pick(rows, False))


if __name__ == "__main__":
    main()
