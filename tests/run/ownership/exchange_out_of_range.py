from collections.abc import Iterator

from typethon import inout


def turned(rows: inout[list[list[int]]], at: int) -> list[int]:
    cur = [0]
    try:
        cur, rows[at] = rows[at], cur
    except IndexError as e:
        print("caught", e, cur)
        cur.append(-1)
    return cur


def carried(rows: inout[list[list[int]]], places: list[int]) -> list[int]:
    held = [9]
    for at in places:
        try:
            rows[at], held = held, rows[at]
        except IndexError:
            held.append(at)
    return held


def turns(rows: inout[list[list[int]]]) -> Iterator[str]:
    held = [100]
    try:
        for at in range(len(rows) + 1):
            held, rows[at] = rows[at], held
            yield f"{at} {held}"
    finally:
        print("held at the end", held)


def taken(rows: inout[list[list[int]]], at: int) -> list[int]:
    old = [7]
    try:
        old, rows[at] = rows[at], []
    except IndexError as e:
        print("not taken", e)
    return old


def taken_entry(table: inout[dict[str, list[int]]], key: str) -> list[int]:
    old = [8]
    try:
        old, table[key] = table[key], [0]
    except KeyError as e:
        print("no entry", e)
    return old


def main() -> None:
    rows = [[1], [2, 3]]
    print(turned(rows, 1), rows)
    print(turned(rows, 5), rows)
    print(carried(rows, [0, 7, 1, 8]), rows)
    try:
        for line in turns(rows):
            print(line)
    except IndexError as e:
        print("caught", e)
    print(rows)
    print(taken(rows, 0), taken(rows, 4), taken(rows, -1), rows)
    table = {"a": [1]}
    print(taken_entry(table, "a"), taken_entry(table, "b"), table)


if __name__ == "__main__":
    main()
