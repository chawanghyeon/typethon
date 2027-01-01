from typethon import borrow


class B:
    def __init__(self, xs: list[int]) -> None:
        self.xs: list[int] = xs.copy()


def m1(rows: list[list[int]]) -> None:
    rows[0].append(3)


def m2(rows: list[list[int]]) -> None:
    row = rows[0]
    row[0] = 3


def m3(rows: dict[str, list[int]]) -> None:
    rows["a"][0] = 3


def m4(rows: list[B]) -> None:
    rows[0].xs[0] = 3


def m5(b: B) -> None:
    b.xs[0] += 3


def m6(rows: list[list[list[int]]]) -> None:
    rows[0][0][0] = 3


def m7(rows: list[list[int]]) -> None:
    rows[0][0] += 3


def m8(rows: list[list[int]]) -> None:
    for row in rows:
        row[0] = 3


def m9(rows: list[list[int]]) -> None:
    del rows[0][0]


def m10(rows: list[list[int]]) -> None:
    rows[0], rows[1] = rows[1], rows[0]


def m11(rows: list[list[int]]) -> None:
    rows[0][0:1] = [4]


def first(rows: list[list[int]], n: int) -> borrow[list[int]]:
    return rows[n]


def m12(rows: list[list[int]]) -> None:
    first(rows, 0).append(3)


def m13(rows: list[list[int]], c: bool) -> None:
    (rows[0] if c else rows[1]).append(3)


def m14(rows: list[list[int]]) -> None:
    rows[0].sort()


def m15(d: dict[str, list[int]]) -> None:
    for row in d.values():
        row.append(1)


def m16(d: dict[str, list[int]]) -> None:
    row = d.get("a")
    if row is not None:
        row.append(1)


def m17(rows: list[B]) -> None:
    b = rows[0]
    b.xs.append(2)


def main() -> None:
    print(1)


if __name__ == "__main__":
    main()
