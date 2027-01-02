import re
from typing import Protocol


class Named(Protocol):
    def name(self) -> str: ...


class Animal:
    def __init__(self, n: int) -> None:
        self.n: int = n


class Holder[T: Animal]:
    def __init__(self, x: T) -> None:
        self.n: int = x.n


def two[T: (int, str)](x: T) -> T:
    return x


def named[T: Named](x: T) -> int:
    return 3


def keep[T: Animal](x: T) -> int:
    return 3


def main() -> None:
    print(re.escape(3))
    print(two(2.5))
    print(named(3))
    print(keep("a"))
    h: Holder[int] = Holder(3)


if __name__ == "__main__":
    main()
