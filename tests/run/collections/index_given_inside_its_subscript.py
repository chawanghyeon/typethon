from typethon import inout


def ahead(xs: list[int], start: int) -> int:
    i = start
    if 0 <= i and i < len(xs):
        return xs[i] * 100 + xs[(i := i + 1)] * 10 + xs[i]
    return -1


def back(xs: list[int]) -> list[int]:
    out: list[int] = []
    k = len(xs)
    while k >= 0:
        out.append(xs[(k := k - 2)])
        out.append(k)
    return out


def stored(xs: inout[list[int]], start: int) -> None:
    i = start
    while i < len(xs):
        xs[i] = (i := i + 1) * 10
        xs[(i := i + 1)] = i


def tried(kind: int, xs: inout[list[int]], start: int) -> str:
    try:
        if kind == 0:
            return str(ahead(xs, start))
        if kind == 1:
            return str(back(xs))
        stored(xs, start)
    except IndexError as e:
        return f"{e} {xs}"
    return str(xs)


def main() -> None:
    for kind in range(3):
        for size in range(5):
            for start in (0, 1, size - 1):
                xs = list(range(1, size + 1))
                print(kind, size, start, tried(kind, xs, start))


if __name__ == "__main__":
    main()
