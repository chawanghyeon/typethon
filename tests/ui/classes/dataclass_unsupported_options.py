from dataclasses import dataclass


@dataclass(order=True)
class Ordered:
    x: int


@dataclass(eq=False)
class Identity:
    x: int


@dataclass(unsafe_hash=True)
class Hashed:
    x: int


@dataclass(frozen=1)
class Truthy:
    x: int


@dataclass(init=False, bogus=True)
class Odd:
    x: int


@dataclass(True)
class Positional:
    x: int


def main() -> None:
    print(Ordered(1), Identity(1), Hashed(1), Truthy(1), Odd(1), Positional(1))


if __name__ == "__main__":
    main()
