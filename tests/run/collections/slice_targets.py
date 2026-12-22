from dataclasses import dataclass


@dataclass
class P:
    n: int


def made(n: int) -> list[P]:
    return [P(i) for i in range(n)]


def show(xs: list[int]) -> None:
    print(xs, len(xs))


def main() -> None:
    xs = [0, 1, 2, 3, 4, 5, 6, 7]
    xs[2:4] = [10, 11, 12]
    show(xs)
    xs[1:6] = []
    show(xs)
    xs[:] = [1, 2, 3]
    show(xs)
    xs[5:9] = [9]
    show(xs)
    xs[-1:] = [7, 8]
    show(xs)
    xs[3:1] = [5, 5]
    show(xs)
    xs[:0] = [0]
    show(xs)
    xs[-99:99] = [4, 4]
    show(xs)
    xs[2:] = [1, 2, 3, 4]
    xs[::2] = [100, 200, 300]
    show(xs)
    xs[::-1] = [1, 2, 3, 4, 5, 6]
    show(xs)
    xs[3:0:-1] = [7, 8, 9]
    show(xs)
    xs[::1] = [5]
    show(xs)
    xs[1:] = xs
    show(xs)
    xs[2:4] = xs[0:5]
    show(xs)
    xs[:] = xs
    xs[:2] = xs[-2:]
    show(xs)
    del xs[1:3]
    show(xs)
    del xs[::2]
    show(xs)
    del xs[:]
    show(xs)
    deleted()
    strings()
    objects()
    failed()


def deleted() -> None:
    ys = [1, 2, 3, 4, 5, 6, 7, 8, 9]
    del ys[-2:], ys[0:1], ys[1]
    show(ys)
    del ys[::-2]
    show(ys)
    del ys[5:1], ys[9:], ys[-99:1]
    show(ys)


def strings() -> None:
    ws = ["a", "bb", "ccc", "dddd"]
    ws[1:3] = ["x" * 3, "y" * 4, "z"]
    print(ws)
    ws[0:2] = ws[2:4]
    del ws[1:2]
    print(ws)
    ws[::2] = ["p" + w for w in ws[::2]]
    print(ws)


def objects() -> None:
    rows = [[1], [2], [3]]
    rows[1:2] = [[7, 8], [9]]
    rows[0:1] = [[len(rows)] for _ in range(2)]
    del rows[2:]
    print(rows)
    rows[1:] = made_rows()
    print(rows)
    ps = made(3)
    ps[1:2] = made(2)
    ps[0:1] = []
    ps[::2] = made(2)
    del ps[-1:]
    print(ps)
    ps[1:] = [P(9)]
    print(ps)


def failed() -> None:
    ys = [1, 2, 3, 4]
    ws = ["a", "b"]
    ps = made(2)
    try:
        ys[::2] = [1, 2, 3, 4, 5, 6, 7, 8]
    except ValueError as e:
        print(e)
    try:
        ws[::-1] = ["a"]
    except ValueError as e:
        print(e)
    k = 0
    try:
        ps[::-1] = made(5)
    except ValueError as e:
        print(e)
        k += 1
    print(k, ps)


def made_rows() -> list[list[int]]:
    return [[4], [5, 6]]


if __name__ == "__main__":
    main()
