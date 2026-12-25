def sqrt(x: float) -> float:
    return x


def root() -> float:
    from math import sqrt

    return sqrt(4.0)


def folder() -> str:
    try:
        import os

        return os.getcwd()
    except OSError:
        return ""


def rounded() -> int:
    import math as sqrt
    import time

    return sqrt.floor(2.5) + int(time.time() > 0)


def main() -> None:
    print(sqrt(root()), folder() != "")
    print(rounded())


if __name__ == "__main__":
    main()
