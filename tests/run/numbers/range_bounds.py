def count(start: int, stop: int, step: int) -> int:
    n = 0
    for _ in range(start, stop, step):
        n += 1
    return n


def main() -> None:
    m = 9223372036854775807
    lo = -m - 1
    print([i for i in range(m - 5, m, 4)])
    print([i for i in range(lo + 5, lo, -4)])
    print([i for i in range(m - 3, m, 2)])
    print([i for i in range(m - 2, m)])
    print(count(m, lo, -m), count(lo, m, m), count(-m, m, 4611686018427387904))
    print([i for i in range(10, 0, -3)], [i for i in range(0, 10, 4)], count(5, 5, 1), count(5, 0, 1))


if __name__ == "__main__":
    main()
