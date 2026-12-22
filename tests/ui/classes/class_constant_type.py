from dataclasses import dataclass
from typing import ClassVar


@dataclass
class A:
    n: int
    NAME: ClassVar[str] = 3
    SIZE = 1


@dataclass
class B(A):
    SIZE = "big"


def main() -> None:
    print(A(1).n, B(1).n)


if __name__ == "__main__":
    main()
