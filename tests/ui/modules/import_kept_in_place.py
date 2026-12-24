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


def unused() -> None:
    import math
    import time


def main() -> None:
    print(sqrt(root()), folder() != "")
    unused()


if __name__ == "__main__":
    main()
