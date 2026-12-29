import math
from math import gcd, lcm
from typing import NamedTuple


class Vec(NamedTuple):
    x: float
    y: float


def main() -> None:
    v = Vec(3.0, 4.0)
    axis = (1, 2, 2)
    xs = [1.5, 2.0, 6.0]
    print(math.hypot(*v), math.hypot(*axis), math.hypot(*xs), math.hypot(*[n for n in range(20)]))
    print(math.dist(v, Vec(0.0, 0.0)), math.dist(v, (0, 1)), math.dist([0.0, 1.0], v))
    print(gcd(*[12, 18, 30]), lcm(*[x * 2 for x in (2, 3, 5)]), gcd(*(4, 6)), lcm(*axis))
    ns: list[int] = []
    print(gcd(*ns), lcm(*ns), gcd(*[-4]), lcm(*[-4]), math.hypot(*ns), lcm(*[3, 0]))
    try:
        print(lcm(*[2**62, 3]))
    except OverflowError:
        print("too large")


if __name__ == "__main__":
    main()
