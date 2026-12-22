from decimal import Decimal


def total(prices: list[Decimal]) -> Decimal:
    return sum(prices, Decimal(0))


def main() -> None:
    a = Decimal("1.10")
    b = Decimal("2.205")
    print(a + b, a - b, a * b, a / b)
    print(Decimal(10) / Decimal(4), Decimal(1) / Decimal(3), Decimal(2) / Decimal(3))
    print(
        Decimal(7) // Decimal(2),
        Decimal(-7) // Decimal(2),
        Decimal(7) % Decimal(3),
        Decimal(-7) % Decimal(3),
    )
    print(Decimal("1.5") ** 3, Decimal(2) ** 10, Decimal(2) ** -2)
    print(a + 1, 2 * a, a - 1, 1 - a)
    print(-a, +a, abs(Decimal("-3.50")), -Decimal(0))
    print(Decimal("0.1") + Decimal("0.2"), Decimal("0.1") + Decimal("0.2") == Decimal("0.3"))
    print(Decimal("1E+3"), Decimal("1E+3") + 1, Decimal("0.000001"), Decimal("0.0000001"))
    print(Decimal(5), Decimal(-12), Decimal(0.5), Decimal(0.1))  # noqa: RUF032
    print(repr(Decimal("3.14")), str(Decimal("3.14")), Decimal("  42  "), Decimal("1_000.5"))  # noqa: FURB157
    print(Decimal("123456789012345678901234567890") + Decimal(1))  # noqa: FURB157
    print(Decimal("12345678901234567890123456789012345678901234567890") * 2)  # noqa: FURB157
    print(Decimal(1) / Decimal(7))
    print(Decimal("9999999999999999999999999999") + Decimal(1))  # noqa: FURB157
    c = Decimal("1.00")
    c += Decimal("2.5")
    c *= 2
    c -= Decimal("0.5")
    print(c)
    print(total([Decimal("0.10"), Decimal("0.20"), Decimal("0.30")]))
    print(total([]))


if __name__ == "__main__":
    main()
