import math


def main() -> None:
    words = ["a", "b"]
    parts = (1.5, 2)
    print(math.hypot(*words))
    print(math.gcd(*parts))


if __name__ == "__main__":
    main()
