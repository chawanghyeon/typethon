import math

from __future__ import annotations


def area(radius: float) -> float:
    return math.floor(math.pi * radius * radius * 100) / 100


def main() -> None:
    print(area(2.0))


if __name__ == "__main__":
    main()
