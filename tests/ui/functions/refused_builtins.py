import math


def main() -> None:
    data = b"abc"
    print(memoryview(data))
    print(id(data))
    print(slice(1, 2))
    print(callable(main))
    print(vars(data))
    print(eval("1 + 1"))
    print(math.gamma(1.0), math.lgamma(2.0))


if __name__ == "__main__":
    main()
