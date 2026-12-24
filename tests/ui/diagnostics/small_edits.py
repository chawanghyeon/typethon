import math
import sys
from enum import IntEnum


class Code(IntEnum):
    OK = 0
    BAD = 3


DOT = "·"
DOT = "·"


def total(xs: list[float]) -> float:
    plain = sum(xs)
    doubled = sum(x * 2 for x in xs)
    added = sum((x + 1 for x in xs))
    lines = sum(
        # the items
        [x for x in xs]
    )
    return plain + doubled + added + lines + math.prod(xs)


def at(x: str | None) -> bool:
    found = "@" in x
    return found


def run() -> Code:
    if sys.version_info >= (3, 8):
        print(sys.platform)
    return Code.OK


def has(x: str | None, y: str) -> bool:
    return y in (x, "b", None) or y == "c"


def main() -> None:
    print(total([1.0, 2.0]), has("a", "a"), DOT, at("a@b"))
    sys.exit(run())



if __name__ == "__main__":
    main()
