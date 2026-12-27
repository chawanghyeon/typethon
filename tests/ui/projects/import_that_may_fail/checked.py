import sys

if sys.version_info < (3, 8):
    raise ImportError("this file needs Python 3.8")


def size(xs: list[int]) -> int:
    return len(xs)
