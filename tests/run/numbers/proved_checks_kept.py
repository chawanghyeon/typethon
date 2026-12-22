def halves(n: int) -> int:
    total = 0
    for i in range(n):
        total += i // 2 + i % 3 + (i + 1) - (i - 1)
    return total


def divide(a: int, b: int) -> None:
    try:
        print(a // b + a % b)
    except ZeroDivisionError as e:
        print(e)


def guarded(a: int, b: int) -> int:
    if b != 0:
        return a // b
    return 0


def edge(x: int) -> int:
    if x < 9223372036854775807:
        return x + 1
    return x


def at_the_edge() -> None:
    top = 9223372036854775806
    print(top + 1, top - 1, -top - 1)
    i = 0
    while i < 3:
        top = top - i
        i += 1
    print(top, edge(top), edge(9223372036854775807))


def counters() -> None:
    n = 0
    for i in range(1000):
        n += i
    j = 0
    while j < 10:
        j += 2
    print(n, j, (n + j) * 2, n // 7, n % 7)


def main() -> None:
    print(halves(10), halves(0))
    for b in [3, -3, 0]:
        divide(17, b)
        print(guarded(17, b))
    at_the_edge()
    counters()


if __name__ == "__main__":
    main()
