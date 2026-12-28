import functools
from collections.abc import Callable
from dataclasses import dataclass


def named(func: Callable[[int], int]) -> Callable[[int], int]:
    @functools.wraps(func)
    def wrapper(n: int) -> int:
        print("call", func.__name__)
        return func(n)

    return wrapper


class Account:
    __slots__ = ("__total", "owner")

    def __init__(self, owner: str, start: int) -> None:
        self.owner: str = owner
        self.__total: int = start

    def balance(self) -> int:
        return self.__total + self.__fee()

    def __fee(self) -> int:
        return 1


class Savings(Account):
    __RATE = 3

    def __init__(self, start: int, rate: int) -> None:
        super().__init__("s", start)
        self.__total: int = rate * self.__RATE

    def rate(self) -> int:
        return self.__total + self.__fee()

    def __fee(self) -> int:
        return 20

    @staticmethod
    @named
    def __twice(n: int) -> int:
        return n * 2

    def doubled(self) -> int:
        return self.__twice(self.__total)


@dataclass
class Point:
    x: int
    __hidden: int = 7

    def shifted(self, __by: int) -> int:
        return self.x + __by + self.__hidden


class Tree:
    class __Leaf:
        def __init__(self, value: int) -> None:
            self.value: int = value

    def __init__(self, values: list[int]) -> None:
        self.__leaves: list[int] = [Tree.__Leaf(v).value for v in values]

    def total(self) -> int:
        return sum(self.__leaves)


def main() -> None:
    s = Savings(100, 3)
    print(s.balance(), s.rate(), s.doubled())
    accounts: list[Account] = [Account("a", 5), Savings(7, 1)]
    print([a.balance() for a in accounts])
    print(s._Account__total, s._Savings__total)
    p = Point(1)
    print(p, p.shifted(2), p == Point(1, 8), p._Point__hidden)
    print(Tree([1, 2, 3]).total())


if __name__ == "__main__":
    main()
