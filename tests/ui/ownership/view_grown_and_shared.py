def shared(rows: list[list[int]]) -> None:
    top = [rows[0]]
    top.append([7])
    top[0].append(1)
    print(rows, top)


def source_changed() -> None:
    rows = [[1], [2]]
    top = rows[:1]
    top.append([7])
    rows[0].append(5)
    print(rows, top)


def looped(rows: list[list[int]]) -> None:
    top = rows[:2]
    top.append([7])
    for t in top:
        t.append(0)
    print(rows)


def plain(rows: list[list[int]]) -> None:
    top = rows[:1]
    top.append([7])
    print(top, rows)


def main() -> None:
    shared([[1], [2]])
    source_changed()
    looped([[1], [2]])
    plain([[1], [2]])


if __name__ == "__main__":
    main()
