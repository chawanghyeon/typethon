import math


def main() -> None:
    for x in [0.5, 1.0, 2.5, 100.0, -3.0]:
        print(round(math.erf(x), 12), round(math.erfc(x), 12), round(math.cbrt(x), 12), round(math.exp2(x), 12))
    print(math.ulp(1.0), math.ulp(0.0), math.ulp(-2.5), math.ulp(1e300), math.ulp(math.inf), math.ulp(5e-324))
    print(math.nextafter(1.0, 2.0), math.nextafter(1.0, 0.0), math.nextafter(0.0, 1.0), math.nextafter(2.0, 2.0))
    print(math.remainder(7.0, 2.0), math.remainder(7.5, 2.0), math.remainder(-7.0, 3.0), math.remainder(10, 4))
    print(math.ldexp(1.0, 4), math.ldexp(0.75, -2), math.ldexp(3, 2), math.ldexp(1.0, -1074), math.ldexp(0.0, 10))
    print(math.modf(3.75), math.modf(-3.75), math.modf(0.0), math.modf(5.0), math.modf(-0.5))
    print(math.frexp(8.0), math.frexp(0.1), math.frexp(-3.0), math.frexp(0.0), math.frexp(5e-324))
    whole, frac = math.modf(2.5)
    mant, exp = math.frexp(1024.0)
    print(whole + frac, mant * 2**exp, exp)
    print(math.trunc(2.7), math.trunc(-2.7), math.trunc(5), math.trunc(-0.5), math.trunc(1e18))
    print(
        math.gcd(), math.gcd(-12), math.gcd(12, 18, 27), math.gcd(0, 0, 0), math.gcd(2 * 3 * 5, 3 * 5 * 7, 5 * 7 * 11)
    )
    print(math.lcm(), math.lcm(-4), math.lcm(4, 6, 10), math.lcm(3, 0, 5), math.lcm(2, 3, 5, 7))
    print(math.copysign(1, -0.0), math.fmod(-7, 3), math.log(27, 3), math.log1p(1e-10), math.expm1(1e-10))
    print(math.isqrt(0), math.isqrt(10**18), math.comb(30, 15), math.perm(10, 3), math.perm(5), math.prod([1, 2, 3, 4]))
    print(math.fsum([0.1] * 10), math.prod([1.5, 2.0], start=1.0), math.dist((0, 0), (3, 4)), math.hypot(1, 2, 2))
    print(math.isclose(1.0, 1.0 + 1e-10), math.isclose(1.0, 1.1), math.isclose(0.0, 1e-12, abs_tol=1e-9))
    pairs = [(12, 18), (7, 21), (9, 6)]
    print([math.gcd(a, b, 6) for a, b in pairs], [math.lcm(a, b, 2) for a, b in pairs])


if __name__ == "__main__":
    main()
