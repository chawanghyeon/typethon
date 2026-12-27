from decimal import Context, Decimal, InvalidOperation


def made(ctx: Context, text: str) -> None:
    print(repr(text), Decimal(text))
    try:
        print(ctx.create_decimal(text))
    except InvalidOperation:
        print("InvalidOperation")


def main() -> None:
    ctx = Context(prec=4)
    for text in ("1.23456", " 1.5", "1.5\n", "1_000", "-0.00", "Infinity"):
        made(ctx, text)


if __name__ == "__main__":
    main()
