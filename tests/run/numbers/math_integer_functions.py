import math


def attempt(name: str, n: int, k: int) -> str:
    text = ""
    try:
        if name == "factorial":
            text = str(math.factorial(n))
        elif name == "isqrt":
            text = str(math.isqrt(n))
        elif name == "comb":
            text = str(math.comb(n, k))
        elif name == "perm":
            text = str(math.perm(n, k))
        elif name == "perm1":
            text = str(math.perm(n))
        else:
            text = str(pow(n, k, 0))
    except ValueError as e:
        text = f"ValueError: {e}"
    return text


def main() -> None:
    print(math.gcd(12, 18), math.gcd(-12, 18), math.gcd(0, 0), math.gcd(0, -5), math.gcd(2**62, 2**40))
    print(math.lcm(4, 6), math.lcm(-4, 6), math.lcm(0, 5), math.lcm(21, 6), math.lcm(2**31, 3))
    print(math.factorial(0), math.factorial(1), math.factorial(5), math.factorial(20))
    print(math.comb(5, 2), math.comb(60, 30), math.comb(10, 0), math.comb(5, 7), math.comb(66, 33), math.comb(66, 66))
    print(
        math.perm(5),
        math.perm(5, 2),
        math.perm(3, 5),
        math.perm(0),
        math.perm(20),
        math.perm(20, 20),
        math.perm(30, 40),
    )
    for n in [0, 1, 2, 3, 4, 15, 16, 17, 99, 100, 10**18, 2**62, 9223372036854775807]:
        print(n, math.isqrt(n))
    print(pow(2, 10), pow(2.0, 3), pow(2, 0.5), pow(-8.0, 3), pow(2, 10, 1000), pow(-3, 2, 5), pow(3, 2, -5))
    print(pow(2, 62, 10**9 + 7), pow(5, 0, 1), pow(0, 0, 7), pow(38, -1, 137), pow(10**18, 10**18, 998244353))
    print(pow(-2, 3, 7), pow(-2, -1, 7), pow(7, 5, -1000), pow(2, 100, -(2**62)), pow(3, -2, 2**62))
    for name, n, k in [("factorial", -1, 0), ("isqrt", -1, 0), ("comb", -1, 2), ("comb", 2, -1), ("perm", -1, 2)]:
        print(attempt(name, n, k))
    for name, n, k in [("perm", 3, -1), ("perm1", -1, 0), ("perm1", 4, 0), ("pow", 2, 3), ("comb", 0, 0)]:
        print(attempt(name, n, k))


if __name__ == "__main__":
    main()
