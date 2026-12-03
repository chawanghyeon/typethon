from typethon import inout, own


def consume(xs: own[list[int]]) -> int:
    return len(xs)


def build(n: int) -> list[int]:
    out: list[int] = []
    for i in range(n):
        out.append(i * i)
    return out


def find(xs: list[list[int]], target: int) -> int:
    for row in xs:
        for x in row:
            if x == target:
                return x
    return -1


def swap_first(a: inout[list[int]], b: inout[list[int]]) -> None:
    t = a[0]
    a[0] = b[0]
    b[0] = t


def main() -> None:
    xs = build(5)
    print(consume(xs))
    xs = build(3)
    rows: list[list[int]] = []
    i = 0
    while i < 4:
        row = build(i + 1)
        rows.append(row)
        i += 1
    print(rows, find(rows, 9), find(rows, 7))
    a = [1, 2]
    b = [3, 4]
    swap_first(a, b)
    print(a, b, xs)
    names = ["a", "b"]
    kept = names if len(names) > 1 else ["none"]
    print(kept)
    words = ["x", "y"]
    joined = ""
    for w in words:
        joined = joined + w
    print(joined, words)


if __name__ == "__main__":
    main()
