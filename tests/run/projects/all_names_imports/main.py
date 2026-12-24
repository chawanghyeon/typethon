from math import pi

import pkg.deep
import tools as kit
from pkg import *  # noqa: F403
from pkg import deep
from pkg.shapes import Square
from tools import LIMIT, double, label
from tools import halve as half

__all__ = ["LIMIT", "Square", "deep", "double", "half", "kit", "label", "main", "named", "pi", "pkg", "shapes"]  # noqa: F405


def named() -> str:
    return "named"


def main() -> None:
    print(pkg.deep.depth(), deep.depth(), kit.double(1), shapes.Square(2).area())  # noqa: F405
    print(Square(3), double(LIMIT), half(9), label(1), named(), pi)


if __name__ == "__main__":
    main()
