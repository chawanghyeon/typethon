import math

TAU: float = 2 * math.pi
HALF_TURN = math.pi / 2


def angle(x: float, scale: float = math.pi / 180.0) -> float:
    return x * scale


def circle(radius: float) -> float:
    return math.pi * radius * radius


def main() -> None:
    print(math.pi, math.e, math.tau, math.inf, -math.inf, math.nan, TAU, HALF_TURN)
    print(angle(90.0), angle(1.0, math.e), circle(2.0), circle(math.inf))
    n = 7
    for x in [0.25, 0.5, 1.0, 3.5, 100.0]:
        print(math.tan(x), math.atan(x), math.sinh(x), math.cosh(x), math.tanh(x))
        print(math.log2(x), math.log10(x), math.log1p(x), math.expm1(x), math.fabs(-x))
        print(math.degrees(x), math.radians(x), math.log(x, 3.0), math.log(x, n), math.sqrt(n), math.exp(n))
    for x in [-1.0, -0.5, 0.0, 0.5, 1.0]:
        print(math.asin(x), math.acos(x), math.fabs(x), math.isfinite(x))
    print(math.log2(8), math.log2(1024), math.log10(1000), math.log10(1), math.log(1), math.fabs(-3))
    print(math.atan2(1.0, -1.0), math.atan2(-0.0, -1.0), math.atan2(3, 4), math.pow(2.0, 10.0), math.pow(2, 0.5))
    print(math.fmod(7.5, 2.0), math.fmod(-7.5, 2.0), math.fmod(7, 3), math.copysign(3.0, -0.0), math.copysign(2, -1))
    print(math.hypot(3.0, 4.0), math.hypot(), math.hypot(-2.5), math.hypot(1, 2, 3), math.hypot(1e200, 1e200, 1e200))
    print(math.hypot(5e-324, 5e-324), math.hypot(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7), math.hypot(3, 4, 12))
    print(math.dist((1.0, 2.0), (4.0, 6.0)), math.dist([0.0, 0.0, 0.0], [1.0, 2.0, 2.0]), math.dist((1, 2), (4.0, 6.0)))
    print(math.dist([1, 2, 3], [4, 6, 3]), math.dist((0.1, 0.2, 0.3), (0.4, 0.5, 0.7)))


if __name__ == "__main__":
    main()
