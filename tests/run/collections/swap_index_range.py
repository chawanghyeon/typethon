from typethon import inout


def swapped(xs: inout[list[int]], i: int, j: int) -> str:
    try:
        xs[i], xs[j] = xs[j], xs[i]
    except IndexError as e:
        return str(e)
    return str(xs)


def main() -> None:
    for i, j in [(0, 2), (-1, 0), (-3, 1), (-4, 0), (0, -5), (3, 0), (-2, -2)]:
        print(i, j, swapped([1, 2, 3], i, j))
    rows = [[1, 2], [3, 4]]
    rows[1][0], rows[1][-1] = rows[1][-1], rows[1][0]
    print(rows)
    try:
        rows[0][-3], rows[0][0] = rows[0][0], rows[0][-3]
    except IndexError as e:
        print(e, rows)
    d = {"a": "x" * 12, "b": "y" * 12}
    d["a"], d["b"] = d["b"], d["a"]
    print(d)


if __name__ == "__main__":
    main()
