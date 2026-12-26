from typing import Final

MOST = 2**63 - 1
LEAST: Final = -(2**63)
SIZE = 2**64 // 1024
HALF = 2**-1
ROOT = 2.0**0.5
UNITS = {"k": 1000, "m": 1000**2, "g": 1024**3}
LIMITS = (2**10, (1 << 63) - 1)


def main() -> None:
    print(MOST, LEAST, SIZE, HALF, ROOT, UNITS, LIMITS)


if __name__ == "__main__":
    main()
