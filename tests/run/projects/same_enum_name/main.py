from enum import Enum

from other import Kind as Other
from other import describe


class Kind(Enum):
    SMALL = 1


def main() -> None:
    print(repr(Kind.SMALL), [Kind.SMALL], repr(Other.WIDE), [Other.WIDE])
    print(describe(Other.WIDE), Kind.SMALL)


if __name__ == "__main__":
    main()
