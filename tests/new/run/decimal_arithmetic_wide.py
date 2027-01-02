from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, getcontext, localcontext


def main() -> None:
    a = Decimal("1.10")
    b = Decimal("2.205")
    print(a + b, a * b, a / b, a - b, -a, a // b, b % a, repr(a))
    print(b.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), a == 1, a > 1, 2 * a, a + 1)
    print(Decimal(1) / 3, Decimal(0.1), Decimal(2).sqrt(), Decimal(10) ** -3)
    with localcontext() as ctx:
        ctx.prec = 50
        print(Decimal(1) / 7)
    print(Decimal(1) / 7, getcontext().prec)
    try:
        Decimal("x")
    except InvalidOperation as err:
        print(err)
    print(f"{Decimal('1234567.891'):,.2f} {Decimal('0.5'):.1%} {a:>10}", hash(Decimal("1.5")) == hash(1.5))
    for top, bottom in [("1", "3"), ("2", "7e10"), ("10", "4"), ("123456789012345678901", "3"), ("1", "99999999999999999999999"), ("5", "0.00032")]:
        print(Decimal(top) / Decimal(bottom), Decimal(top) // Decimal(bottom), Decimal(top) % Decimal(bottom))
    wide = Decimal("98765432109876543210.123456789")
    print(wide * wide, wide + 1, wide.sqrt(), wide.quantize(Decimal("0.01")), f"{wide:,.3f}", hash(wide))
    print(sum([a, b], Decimal(0)), max(a, b), sorted([b, a]), float(a), int(b), round(b, 1), round(b))


if __name__ == "__main__":
    main()
