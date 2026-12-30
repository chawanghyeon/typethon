BIG = 9223372036854775807
SMALL = -9223372036854775808


def halves(a: int, b: int) -> None:
    print(a // b, a % b, a / b, -a // b, -a % b, a // -b, a % -b)


def reals(a: float, b: float) -> None:
    print(a // b, a % b, a / b, -a // b, -a % b, a // -b, a % -b, a * b, a - b)


def compared(n: int, x: float) -> None:
    print(n < x, n <= x, n == x, n != x, n > x, n >= x, x < n, x == n)


def rounded(x: float) -> None:
    print(round(x), round(x, 1), round(x, 2), round(x, -1), int(x), abs(x), sep="|")


def main() -> None:
    for a in range(1, 12, 3):
        for b in range(1, 6, 2):
            halves(a, b)
            reals(a * 0.7, b * 1.3)
    print(BIG / 3, BIG / SMALL, SMALL / 7, SMALL / SMALL, BIG / (BIG - 1), 1 / BIG)
    print(BIG // -1, SMALL % -1, SMALL // 2, SMALL % 10, BIG % -10)
    compared(BIG, 9223372036854775807.0)
    compared(9007199254740993, 9007199254740992.0)
    compared(3, 1e999 - 1e999)
    compared(SMALL, -1e999)
    compared(-3, -3.5)
    for x in range(-7, 8, 2):
        rounded(x / 2)
        rounded(x * 12.345)
    print(round(1234, -2), round(1250, -2), round(1350, -2), round(-15, -1), round(25, -1), round(7))
    print(round(SMALL, -2), round(BIG, -13), round(BIG, -20), 0.0 ** -1e999, 0.0 ** 1e999)
    print(2 ** 62, (-3) ** 3, (-1) ** 1001, 0 ** 0, 2.0 ** -1, 2 ** 0.5, 0.0 ** 0, pow(3, 200, 1000007))
    print(1 << 62, -1 << 63, 5 >> 1, -5 >> 1, -5 >> 100, 6 & 3, 6 | 3, 6 ^ 3, ~6)
    print(1e16, 1e15, 123456789012345680.0, 0.0001, 0.00001, 1.5e300 * 1e10, -0.0, 5e-324, 1e22)
    print(1e999, -1e999, 1e999 - 1e999, 0.1 + 0.2, 1 / 3, 100.0, 1e2)
    print(min(3, 1, 2), max(1.5, 2.5), max(-1, -2), abs(-5), abs(-5.5), int(-2.9), float(7), bool(0), bool(0.5))
    print(int(True) + 1, True and False, not 0, 3 or 4, 0 or 5, 0 and 5, True == 1)


if __name__ == "__main__":
    main()
