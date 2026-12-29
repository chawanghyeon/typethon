import math


def main() -> None:
    print(math.asinh(1.0), math.asinh(-2), math.acosh(2.0), math.acosh(1), math.atanh(0.5), math.atanh(-0.25))
    print(math.asinh(float("inf")), math.acosh(float("inf")))


if __name__ == "__main__":
    main()
