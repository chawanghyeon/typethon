from decimal import Decimal


def main() -> None:
    a = Decimal("1.10")
    b = Decimal("1.1")
    print(a == b, a < b, a <= b, a > b, a != b)
    print(Decimal(2) == 2, Decimal("2.5") > 2, Decimal("2.5") < 3, 2 < Decimal("2.5"), 2 == Decimal("2.0"))
    print(Decimal("0.5") == 0.5, Decimal("0.1") == 0.1, Decimal("0.5") < 0.75, 0.25 < Decimal("0.5"))
    xs = [Decimal("3.5"), Decimal(-1), Decimal("2.25"), Decimal(10)]
    print(sorted(xs), min(xs), max(xs), sum(xs, Decimal(0)))
    print(sorted(xs, reverse=True))
    print(min(Decimal(1), Decimal(2)), max(Decimal(1), Decimal("1.0")))
    d = Decimal("1234567.891")
    print(f"{d}", f"{d:.2f}", f"{d:,.2f}", f"{d:>15,.1f}", f"{d:e}", f"{d:.3e}", f"{d:+.0f}", f"{d:%}")
    print(f"{Decimal('0.5'):.0f}", f"{Decimal('1.5'):.0f}", f"{Decimal('2.5'):.0f}", f"{Decimal('-0.001'):.2f}")
    print(f"{Decimal(12):05}", f"{Decimal('12.5'):<8}|", f"{Decimal('12.5'):^9}|", f"{Decimal('1E+3'):f}")
    print(f"{d!r}", f"{Decimal('NaN')}", f"{Decimal('-Infinity')}")
    prices: dict[Decimal, str] = {Decimal("1.0"): "one", Decimal("2.50"): "two and a half"}
    print(prices[Decimal(1)], prices[Decimal("2.5")], Decimal("1.00") in prices)
    seen = {Decimal(1), Decimal("1.0"), Decimal("1.00"), Decimal(2)}
    print(len(seen))
    maybe: Decimal | None = Decimal("4.2")
    if maybe is not None:
        print(maybe + 1)
    pair = (Decimal("1.5"), 2)
    print(pair, [Decimal("0.10")], {"k": Decimal(3)})


if __name__ == "__main__":
    main()
