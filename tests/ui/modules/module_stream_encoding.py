import sys


def plain() -> bool:
    return sys.stdout.encoding == "ascii"
