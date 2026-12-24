from math import floor
from time import monotonic

math = 3


def time() -> float:
    return monotonic()


def main() -> None:
    print(math + floor(2.5), time() > 0)


if __name__ == "__main__":
    main()
