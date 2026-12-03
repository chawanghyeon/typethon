from typethon import inout


def fill(xs: inout[list[int]], seed: int) -> int:
    for i in range(len(xs)):
        seed = (seed * 1103515245 + 12345) % 2147483648
        xs[i] = seed
    return seed


def quicksort(xs: inout[list[int]], lo: int, hi: int) -> None:
    if lo >= hi:
        return
    pivot = xs[(lo + hi) // 2]
    i = lo
    j = hi
    while i <= j:
        while xs[i] < pivot:
            i += 1
        while xs[j] > pivot:
            j -= 1
        if i <= j:
            t = xs[i]
            xs[i] = xs[j]
            xs[j] = t
            i += 1
            j -= 1
    quicksort(xs, lo, j)
    quicksort(xs, i, hi)


def main() -> None:
    n = 200000
    xs: list[int] = []
    for _ in range(n):
        xs.append(0)
    seed = 42
    check = 0
    rounds = 1
    for _ in range(rounds):
        seed = fill(xs, seed)
        quicksort(xs, 0, n - 1)
        check = (check + xs[0] + xs[n // 2] + xs[n - 1]) % 1000000007
    print(check)


if __name__ == "__main__":
    main()
