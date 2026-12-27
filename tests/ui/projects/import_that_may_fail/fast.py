import os

if "NO_FAST" in os.environ:
    raise ImportError("the fast version is turned off")


def total(xs: list[int]) -> int:
    return sum(xs)
