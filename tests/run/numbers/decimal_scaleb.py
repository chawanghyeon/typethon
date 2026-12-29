from decimal import Decimal, InvalidOperation, Overflow, localcontext


def shown(x: Decimal, by: int) -> str:
    try:
        return str(x.scaleb(by))
    except InvalidOperation:
        return "invalid"
    except Overflow:
        return "overflow"


def main() -> None:
    for text in ("123.45", "-0", "0.00", "1E+5", "Infinity", "-Infinity", "NaN12", "sNaN", "9" * 30):
        x = Decimal(text)
        print(text, *[shown(x, by) for by in (0, 2, -2, 7, -30, 999_990, -999_990, 2_000_054, 2_000_055, -2_000_056)])
    cents = 1999
    print(Decimal(cents).scaleb(-2), Decimal("0.075").scaleb(cents % 10))
    with localcontext() as ctx:
        ctx.prec = 3
        print(Decimal(123456).scaleb(-2))


if __name__ == "__main__":
    main()
