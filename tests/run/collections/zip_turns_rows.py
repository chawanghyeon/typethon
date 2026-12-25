def show(m: list[list[int]]) -> None:
    print(
        [list(r) for r in zip(*m, strict=False)], list(zip(*m, strict=False)), [sum(c) for c in zip(*m, strict=False)]
    )
    for col in zip(*m, strict=False):
        print(max(col), end=" ")
    for i, col in enumerate(zip(*m, strict=False)):
        print(i, col, end=" ")
    print()


def main() -> None:
    show([[1, 2, 3], [4, 5, 6]])
    show([[1, 2], [3]])
    show([])
    pairs = [("a", 1), ("b", 2)]
    names, counts = zip(*pairs, strict=True)
    print(names, counts, sum(counts))
    ks, vs = zip(*{"x": 1.5, "y": 2.5}.items(), strict=False)
    print(ks, vs)
    a, b = zip(*sorted((v, k) for k, v in pairs), strict=False)
    print(a, b)
    lo, hi = zip(*[[1, 2], [3, 4]], strict=False)
    print(lo, hi)
    for x, y in zip(*[(1, 2), (3, 4)], strict=True):
        print(x, y)
    xs, ys = map(list, zip(*[(1, 2), (3, 4)], strict=False))
    print(xs, ys)
    widths = [max(len(c) for c in col) for col in zip(*[["a", "bb"], ["ccc", "d"]], strict=False)]
    print(widths)
    none: list[tuple[str, int]] = []
    try:
        p, q = zip(*none, strict=False)
        print(p, q)
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
