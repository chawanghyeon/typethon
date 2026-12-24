from fractions import Fraction


def main() -> None:
    half = Fraction(1, 2)
    half.numerator = 3
    print(half)
    print(Fraction(1, 2.5))


if __name__ == "__main__":
    main()
