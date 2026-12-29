from dataclasses import dataclass

from typethon import inout


@dataclass
class A:
    n: int


@dataclass
class B:
    n: int


@dataclass
class Holder:
    one: A | None = None
    two: A | B | None = None


def bump(x: inout[A]) -> None:
    x.n += 1


def bump_two(x: inout[A | B]) -> None:
    if isinstance(x, A):
        x.n += 1
        x = B(x.n + 10)
    else:
        x.n += 5
        x = A(x.n)


def main() -> None:
    h = Holder(A(1), B(2))
    if h.one is not None:
        bump(h.one)
    if h.two is not None:
        bump_two(h.two)
    print(h)
    v: A | B | None = B(7)
    if v is not None:
        bump_two(v)
        print(v)
    if isinstance(h.two, A):
        print("a", h.two.n)
        for _ in range(2):
            if h.two is not None:
                bump_two(h.two)
    print(h)


if __name__ == "__main__":
    main()
