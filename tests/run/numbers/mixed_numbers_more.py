def powers(n: int, x: float) -> None:
    print(n**2, n**0, 2**n, (-2) ** 63 // 2, n**3 - 1)
    print(x**2, x**0.5, n**x, x**n, n**-1, 4**-2)
    y = x
    y **= 3
    k = n
    k **= 2
    print(y, k)


def comparisons(flag: bool, n: int, x: float) -> None:
    other = not flag
    print(flag == 1, flag < 2, flag > n, flag == x, other < x, n >= flag, x != flag)


def lookups(n: int, x: float) -> None:
    big = 9007199254740993
    near = [9007199254740992.0, 0.5]
    print(n in [1.0, 2.5], x in [1, 2, 3], 3 in [1.0, 2.0], big in near, big - 1 in near)
    print(n in (1.5, 2.0, 3.0), x not in (1, 2), x in (1, 3), n not in [n * 1.0, 0.5])


def main() -> None:
    powers(3, 2.0)
    comparisons(True, 0, 1.0)
    lookups(2, 2.0)


if __name__ == "__main__":
    main()
