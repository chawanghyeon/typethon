from typing import Protocol, TypeVar


class Named(Protocol):
    def name(self) -> str: ...


class Dog:
    def name(self) -> str:
        return "dog"


N = TypeVar("N", bound=Named)


def longest(xs: list[N]) -> N:
    best = 0
    for i, x in enumerate(xs):
        if len(x.name()) > len(xs[best].name()):
            best = i
    return xs[best]


def main() -> None:
    print(longest([Dog()]).name())


if __name__ == "__main__":
    main()
