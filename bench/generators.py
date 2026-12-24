from collections.abc import Iterator

CLOSED = 0


def numbers(n: int, seed: int) -> Iterator[int]:
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        yield seed


def small(n: int, seed: int) -> Iterator[int]:
    for x in numbers(n, seed):
        yield x // 7 % 1000


def evens(n: int, seed: int) -> Iterator[int]:
    for x in small(n, seed):
        if x % 2 == 0:
            yield x


def running_totals(n: int, seed: int) -> Iterator[int]:
    total = 0
    for x in evens(n, seed):
        total = (total + x) % 10007
        yield total


def pairs(n: int, seed: int) -> Iterator[tuple[int, int]]:
    previous = 0
    for x in running_totals(n, seed):
        yield previous, x
        previous = x


def labels(n: int, seed: int) -> Iterator[str]:
    for x in evens(n, seed):
        yield f"item-{x}"


def squares(start: int, count: int) -> Iterator[int]:
    global CLOSED
    try:
        for i in range(start, start + count):
            yield i * i % 101
    finally:
        CLOSED += 1


def count_rises(n: int, seed: int) -> int:
    rises = 0
    for before, after in pairs(n, seed):
        if after > before:
            rises += 1
    return rises


def sum_until_large(groups: int) -> int:
    total = 0
    for group in range(groups):
        for square in squares(group, 8):
            if square > 90:
                break
            total += square
    return total


def main() -> None:
    n_items = 30000
    total = sum(evens(n_items, 1))
    rises = count_rises(n_items, 2)
    letters = sum(len(label) for label in labels(n_items, 3))
    partial = sum_until_large(n_items // 8)
    print(total, rises, letters, partial, CLOSED)


if __name__ == "__main__":
    main()
