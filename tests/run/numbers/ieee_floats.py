import math


def main() -> None:
    zero = 0.0
    print(1.0 / zero, -1.0 / zero, zero / zero, 1 / zero, 5.0 // zero, 5.0 % zero)
    print(math.sqrt(-1.0), math.log(zero), math.log(-1.0))


if __name__ == "__main__":
    main()
