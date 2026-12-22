import math


def main() -> None:
    zero = 0.0
    print(math.asin(2.0), math.acos(-2.0), math.log(zero), math.log(-1.0), math.log2(zero), math.log10(-1.0))
    print(math.log1p(-1.0), math.log1p(-2.0), math.fmod(1.0, zero), math.fmod(math.inf, 2.0), math.sqrt(-4))
    print(math.pow(zero, -1.0), math.pow(-1.0, 0.5), math.pow(10.0, 400.0), math.exp(1000.0), math.cosh(1000.0))
    print(math.sinh(-1000.0), math.log(8.0, 1.0), math.fsum([math.inf, -math.inf]), math.fsum([1e308, 1e308]))
    print(math.hypot(math.inf, math.nan), math.hypot(math.nan, 1.0), math.atan2(zero, zero), math.log(8, 0))


if __name__ == "__main__":
    main()
