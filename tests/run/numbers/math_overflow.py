import math


def attempt(name: str, n: int, k: int) -> str:
    text = ""
    try:
        if name == "factorial":
            text = str(math.factorial(n))
        elif name == "comb":
            text = str(math.comb(n, k))
        elif name == "perm":
            text = str(math.perm(n, k))
        elif name == "lcm":
            text = str(math.lcm(n, k))
        elif name == "gcd":
            text = str(math.gcd(n, k))
        else:
            text = str(math.prod([n, n]))
    except OverflowError as e:
        text = f"OverflowError: {e}"
    return text


def main() -> None:
    least = -9223372036854775807 - 1
    cases = [("factorial", 21, 0), ("comb", 100, 50), ("perm", 21, 21), ("lcm", 2**62, 3), ("gcd", least, 0)]
    cases += [("prod", 2**40, 0), ("gcd", least, least), ("factorial", 20, 0), ("lcm", 2**31, 2**31 + 1)]
    for name, n, k in cases:
        print(attempt(name, n, k))


if __name__ == "__main__":
    main()
