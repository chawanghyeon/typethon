from collections.abc import Iterator


def seen(x: int) -> int:
    print("seen", x)
    return x * 10


def endless() -> Iterator[int]:
    n = 0
    while True:
        yield n
        n += 1


def rows() -> Iterator[list[int]]:
    for i in range(5):
        print("row", i)
        yield [i]


def main() -> None:
    a, b = (seen(x) for x in range(2))
    print(a, b)
    try:
        c, d = (seen(x) for x in range(5))
        print(c, d)
    except ValueError as e:
        print(e)
    try:
        c, d = map(seen, [7, 8, 9, 10, 11])
        print(c, d)
    except ValueError as e:
        print(e)
    try:
        c, d = (seen(x + y) for x in range(3) for y in range(2) if x)
        print(c, d)
    except ValueError as e:
        print(e)
    try:
        c, d = (n for n in endless() if n % 2)
        print(c, d)
    except ValueError as e:
        print(e)
    try:
        p, q = ([*row, 1] for row in rows())
        print(p, q)
    except ValueError as e:
        print(e)
    try:
        c, d = (seen(x) for x in range(1))
        print(c, d)
    except ValueError as e:
        print(e)
    first, *rest = (seen(x) for x in range(4))
    print(first, rest)


if __name__ == "__main__":
    main()
