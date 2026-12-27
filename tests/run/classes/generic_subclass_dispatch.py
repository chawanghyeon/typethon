import copy
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")
T = TypeVar("T")
U = TypeVar("U")


@dataclass
class Pair(Generic[K, V]):
    first: K
    second: V

    def map_second(self, f: Callable[[V], U]) -> "Pair[K, U]":
        return Pair(copy.deepcopy(self.first), f(self.second))

    def describe(self) -> str:
        return f"{self.first}/{self.second}"


@dataclass
class Flip(Pair[V, K]):
    def describe(self) -> str:
        return f"flip {self.second}/{self.first}"


@dataclass
class Named(Pair[str, int]):
    pass


def show(p: Pair[str, int]) -> str:
    return p.describe()


def kind(p: Pair[str, int]) -> str:
    if isinstance(p, Flip):
        return "flip"
    match p:
        case Named(first=x):
            return f"named {x}"
        case _:
            return "pair"


def size(n: int) -> str:
    return "#" * n


def main() -> None:
    plain = Pair("a", 1)
    f: Flip[str, int] = Flip("b", 2)
    print(show(plain), show(f), show(Named("c", 3)))
    print(Named("d", 2).map_second(size), f.map_second(size))
    print(kind(f), kind(plain), kind(Named("e", 1)))
    match plain:
        case Pair(first=x, second=y):
            print(x, y)


if __name__ == "__main__":
    main()
