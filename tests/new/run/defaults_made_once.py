from collections.abc import Iterator
from enum import Enum

class Kind(Enum):
    TEXT = "t"
    NULL = "n"

PRIMES = [2, 3, 5]

def made(name: str) -> list[int]:
    print("made", name)
    return [1, 2]

class A:
    LIMIT = 4
    def __init__(self, kind: Kind = Kind.TEXT, n: int = LIMIT) -> None:
        self.kind: Kind = kind
        self.n: int = n
    def get(self, xs: list[int] = made("get")) -> int:
        return self.n + len(xs)

def total(xs: list[int] = [], d: dict[str, int] = {}, s: set[int] = set(), t: tuple[int, ...] = ()) -> int:
    return len(xs) + len(d) + len(s) + len(t)

def items(xs: list[int] = PRIMES) -> Iterator[int]:
    for x in xs:
        yield x

def maybe(xs: list[int] | None = [7]) -> int:
    return -1 if xs is None else len(xs)

def main() -> None:
    print(total(), total([1]), total(s={1}), list(items()), list(items([9])), maybe(), maybe(None))
    a = A()
    print(a.kind, a.n, a.get(), a.get([]), A(Kind.NULL, 2).kind)

if __name__ == "__main__":
    main()
