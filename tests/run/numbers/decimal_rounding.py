from decimal import (
    ROUND_05UP,
    ROUND_CEILING,
    ROUND_DOWN,
    ROUND_FLOOR,
    ROUND_HALF_DOWN,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    ROUND_UP,
    Decimal,
)


def main() -> None:
    cent = Decimal("0.01")
    for text in ["2.345", "2.355", "-2.345", "2.341", "2.349", "0.005", "1.005", "-0.005"]:
        x = Decimal(text)
        print(
            text,
            x.quantize(cent),
            x.quantize(cent, rounding=ROUND_HALF_UP),
            x.quantize(cent, rounding=ROUND_HALF_DOWN),
            x.quantize(cent, rounding=ROUND_HALF_EVEN),
            x.quantize(cent, rounding=ROUND_UP),
            x.quantize(cent, rounding=ROUND_DOWN),
            x.quantize(cent, rounding=ROUND_CEILING),
            x.quantize(cent, rounding=ROUND_FLOOR),
            x.quantize(cent, rounding=ROUND_05UP),
        )
    print(Decimal("123.456").quantize(Decimal(1)), Decimal("123.456").quantize(Decimal("1E+1")))
    print(Decimal("123.4").quantize(Decimal("0.0001")), Decimal(0).quantize(Decimal("0.00")))
    print(round(Decimal("2.5")), round(Decimal("3.5")), round(Decimal("-2.5")), round(Decimal("2.675"), 2))
    print(round(Decimal("1234.5678"), 2), round(Decimal("1234.5678"), -2), round(Decimal("1234.5678"), 0))
    print(Decimal("2.5").to_integral_value(), Decimal("-7.9").to_integral_value())
    print(Decimal("1.2300").normalize(), Decimal(100).normalize(), Decimal("0.000").normalize())
    print(int(Decimal("7.9")), int(Decimal("-7.9")), float(Decimal("0.1")), float(Decimal("1E+2")))
    print(Decimal("123.45").adjusted(), Decimal("0.00123").adjusted())
    print(Decimal("NaN").is_nan(), Decimal(1).is_nan(), Decimal("Infinity").is_infinite(), Decimal(1).is_finite())
    print(Decimal("-0").is_signed(), Decimal("0.00").is_zero())


if __name__ == "__main__":
    main()
