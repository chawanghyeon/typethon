from dataclasses import dataclass
from typing import ClassVar, Final


def make() -> int:
    return 3


@dataclass
class A:
    n: int
    ONE = make()


@dataclass
class B:
    n: int
    TWO = None


@dataclass
class C:
    n: int
    THREE = [1, 2]


@dataclass
class D:
    n: int
    FOUR: ClassVar[int]


@dataclass
class E:
    n: int
    FIVE = A.ONE


@dataclass
class F:
    n: int
    LATER = EARLIER + 1


EARLIER = 1


@dataclass
class G:
    n: int
    K: Final = 3


@dataclass
class H:
    n: int
    FIRST = SECOND
    SECOND = 1


def main() -> None:
    print(A(1).n)


if __name__ == "__main__":
    main()
