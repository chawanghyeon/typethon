import math


def main() -> None:
    print(0.1 + 0.2, 1e16, 1e15, 1e-5, 0.0001, 123456.789, -0.0, 2.0 / 3.0, 1.0)
    print(7.5 // 2.0, -7.5 // 2.0, 7.5 % -2.0, -7.5 % 2.0, 1 / 3, abs(-1.5), min(1.5, -1.5))
    print(math.sqrt(2.0), math.sin(1.0), math.cos(1.0), math.exp(1.0), math.log(10.0))
    xs = [1.5, 2.25, 1e300 * 10.0]
    print(xs, str(0.1))


if __name__ == "__main__":
    main()
