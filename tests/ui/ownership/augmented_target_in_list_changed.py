from dataclasses import dataclass

from typethon import inout


@dataclass
class A:
    n: int


def bump(xs: inout[list[A]]) -> int:
    xs.reverse()
    return 100


def main() -> None:
    xs = [A(1), A(2)]
    xs[0].n += bump(xs)
    print(xs)


if __name__ == "__main__":
    main()
