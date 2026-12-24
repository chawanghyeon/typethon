from decimal import Decimal
from fractions import Fraction


def either(value: Fraction | Decimal) -> str:
    return str(value)


def main() -> None:
    third, half = Fraction(1, 3), Fraction(1, 2)
    print(third**half)
    print(2**third)
    print(sum([third, half]))
    print(third + Decimal("0.5"))
    print(third < "1")
    print(divmod(7, third))
    print(Fraction.from_decimal(Decimal("0.5")))


if __name__ == "__main__":
    main()
