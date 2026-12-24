import decimal
from decimal import (
    MAX_PREC,
    ROUND_CEILING,
    ROUND_DOWN,
    ROUND_FLOOR,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    ROUND_UP,
    Context,
    Decimal,
    InvalidOperation,
    getcontext,
    localcontext,
    setcontext,
)


def third(digits: int) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = digits
        return Decimal(1) / Decimal(3)


def shown(ctx: Context) -> str:
    return f"{ctx.prec} {ctx.rounding}"


def raise_inside() -> None:
    with localcontext(prec=4):
        raise ValueError(str(Decimal(2) / Decimal(3)))


def precision() -> None:
    print(shown(getcontext()), Decimal(1) / Decimal(7))
    getcontext().prec = 6
    print(Decimal(1) / Decimal(7), Decimal("1234567.8") + Decimal(0), -Decimal("1.23456789"))
    getcontext().prec += 4
    print(getcontext().prec, Decimal(1) / Decimal(7), Decimal(2) ** 70, Decimal(3) ** -5)
    held = getcontext()
    held.prec = 8
    print(getcontext().prec, sum([Decimal("0.123456789"), Decimal(1)], Decimal(0)))
    held.prec -= 3
    print(getcontext().prec, Decimal(123456).normalize(), Decimal("98765.4321") % Decimal(7))
    held.prec = 28


def local() -> None:
    for digits in (1, 2, 5, 40):
        print(digits, third(digits))
    with localcontext() as outer:
        outer.prec = 5
        with localcontext(rounding=ROUND_UP) as inner:
            print(shown(inner), Decimal(1) / Decimal(3))
        print(shown(outer), Decimal(1) / Decimal(3))
    given = Context(prec=3, rounding=ROUND_FLOOR)
    with localcontext(given) as ctx:
        ctx.prec = 7
        print(shown(ctx), shown(given), Decimal(-2) / Decimal(3))
    try:
        raise_inside()
    except ValueError as e:
        print("left with", e)
    print(shown(getcontext()))


def rounding() -> None:
    for mode in (ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_UP):
        with localcontext(prec=3, rounding=mode):
            x = Decimal("2.345")
            cent = Decimal("0.01")
            print(mode, x + 0, -x, x.quantize(cent), round(x, 2), f"{x:.2f}", x.to_integral_value(), round(x))
    with localcontext(rounding=ROUND_FLOOR):
        print(Decimal(1) - Decimal(1), Decimal("-0") + Decimal(0), -Decimal(0), abs(Decimal("-0")))
    print(Decimal(1) - Decimal(1), Decimal("-0") + Decimal(0), -Decimal(0), abs(Decimal("-0")))
    print(Decimal("2.5").to_integral_value(rounding=ROUND_HALF_UP), Decimal("2.5").to_integral_value(ROUND_DOWN))
    picked = ROUND_UP if Decimal(1) > 0 else ROUND_DOWN
    print(Decimal("0.001").quantize(Decimal("0.01"), rounding=picked))


def contexts() -> None:
    ctx = Context(prec=5)
    print(shown(ctx), shown(Context()), shown(ctx.copy()))
    one, three = Decimal(1), Decimal(3)
    print(ctx.divide(one, three), ctx.add(one, three), ctx.subtract(one, three), ctx.multiply(three, three))
    print(ctx.divide_int(Decimal(10), three), ctx.remainder(Decimal(10), three), ctx.power(three, 20))
    print(ctx.sqrt(Decimal(2)), ctx.plus(Decimal("1.2345678")), ctx.minus(Decimal("1.2345678")), ctx.abs(-one))
    print(ctx.create_decimal("3.14159265"), ctx.create_decimal(1234567), ctx.create_decimal(0.1))
    print(ctx.create_decimal(Decimal("-0.00")), ctx.create_decimal_from_float(3.1415926535))
    print(ctx.quantize(Decimal("1.005"), Decimal("0.01")), ctx.normalize(Decimal("1.500")))
    print(ctx.to_integral_value(Decimal("7.5")), Decimal(1) / Decimal(3))
    before = getcontext()
    setcontext(ctx)
    ctx.prec = 4
    print(decimal.getcontext().prec, Decimal(2) / Decimal(3))
    setcontext(before)
    print(getcontext().prec, ctx.prec)


def roots() -> None:
    for text in ("2", "4", "0.25", "1E+3", "1E+4", "0.00", "1E-7", "99999999999999999999999999999999", "Infinity"):
        print(text, Decimal(text).sqrt())
    with localcontext(prec=50):
        print(Decimal(2).sqrt())
    with localcontext(prec=2):
        print(Decimal("1.0000").sqrt(), Decimal(123456).sqrt(), Decimal("152.2756").sqrt())
    try:
        print(Decimal(-1).sqrt())
    except InvalidOperation as e:
        print("InvalidOperation", e)


def errors() -> None:
    for digits in (0, -1, MAX_PREC):
        try:
            print(shown(Context(prec=digits)))
        except ValueError as e:
            print("ValueError", e)
    try:
        getcontext().rounding = "ROUND_NEAREST".lower()
    except TypeError as e:
        print("TypeError", e)
    try:
        with localcontext(prec=3):
            print(Decimal("123.45").quantize(Decimal("0.1")))
    except InvalidOperation as e:
        print("InvalidOperation", e)
    print(shown(getcontext()))


def main() -> None:
    precision()
    local()
    rounding()
    contexts()
    roots()
    errors()


if __name__ == "__main__":
    main()
