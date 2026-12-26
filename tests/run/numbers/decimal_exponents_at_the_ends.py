from decimal import Decimal, DecimalException

TEXTS = (
    "1E999999999999999999",
    "1E1000000000000000000",
    "0.1E1000000000000000000",
    "0.0E1000000000000000000",
    "00E1000000000000000000",
    "001E999999999999999999",
    "1.5E999999999999999999",
    "15E999999999999999998",
    "15E999999999999999999",
    "1E-1999999999999999997",
    "1E-1999999999999999998",
    "1.5E-1999999999999999996",
    "0.00E-1999999999999999997",
    "1E9223372036854775807",
    "1E9223372036854775808",
    "1E-9223372036854775809",
    "-1E+39223372036854775808",
    "1E99999999999999999999999999999999",
    "0E-99999999999999999999999999999999",
    "1E",
    "1E+",
    "1E1x",
)


def used(value: Decimal, other: Decimal) -> None:
    print(value < other, value == other, value.adjusted(), value.is_zero())
    try:
        print(value + other, value * other, value / other)
    except DecimalException as e:
        print(type(e).__name__, e)
    try:
        print(value.quantize(other), int(value) if value < 1 else "large")
    except DecimalException as e:
        print(type(e).__name__, e)


def main() -> None:
    kept: list[Decimal] = []
    for text in TEXTS:
        try:
            kept.append(Decimal(text))
            print(text, repr(kept[-1]))
        except DecimalException as e:
            print(text, type(e).__name__, e)
    for value in kept:
        used(value, Decimal("1.5"))
        used(Decimal(-2), value)
        used(value, Decimal("1E-1999999999999999997"))


if __name__ == "__main__":
    main()
