import functools
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from operator import attrgetter, itemgetter


@dataclass
class Maker:
    name: str


@dataclass
class Car:
    maker: Maker
    speed: int
    price: float


def scale(factor: int, n: int) -> int:
    return factor * n


def joined(a: str, b: str, sep: str = "-", *, end: str = "!") -> str:
    return a + sep + b + end


def longest(words: list[str], least: int) -> str:
    return max([w for w in words if len(w) >= least], default="none")


def twice(f: Callable[[int], int], n: int) -> int:
    return f(f(n))


def tripled() -> Callable[[int], int]:
    return partial(scale, 3)


def plain() -> None:
    double = partial(scale, 2)
    print(double(4), twice(double, 5), twice(partial(scale, 10), 1), tripled()(7))
    print(sorted([3, 1, 2], key=partial(scale, -1)), list(map(partial(scale, 5), [1, 2])))
    hello = functools.partial(joined, "hello", sep=", ", end=".")
    print(hello("you"), partial(joined, "a", "b")())
    words = ["a", "bcd", "ef"]
    least = partial(longest, words)
    print(least(2), least(9))
    add: Callable[[int], int] = partial(lambda a, b: a + b, 4)
    print(add(5))


def getters() -> None:
    pairs = [(2, "b"), (1, "c"), (3, "a")]
    print(sorted(pairs, key=itemgetter(0)), sorted(pairs, key=itemgetter(1)), max(pairs, key=itemgetter(0)))
    print(sorted(pairs, key=itemgetter(1, 0), reverse=True), list(map(itemgetter(1), pairs)))
    rows = [{"n": 2, "k": 1}, {"n": 1, "k": 5}]
    rows.sort(key=itemgetter("n"))
    print(rows, itemgetter("k", "n")(rows[0]))
    cars = [Car(Maker("vw"), 180, 20.5), Car(Maker("bmw"), 240, 50.0), Car(Maker("kia"), 180, 15.0)]
    cars.sort(key=attrgetter("speed", "price"))
    print([c.maker.name for c in cars], min(cars, key=attrgetter("maker.name")).price)
    at = 1
    print(sorted(rows_of(), key=itemgetter(at)))


def rows_of() -> list[list[int]]:
    return [[1, 9], [2, 3], [0, 5]]


def twice_shown(show: Callable[[int], str]) -> str:
    return show(1) + show(2)


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def shown(self, mark: str, by: int) -> str:
        return mark + self.name * by

    def both(self) -> None:
        print(twice_shown(partial(self.shown, "<")), list(map(partial(self.shown, by=3), ["a", "b"])))


class Round(Shape):
    def shown(self, mark: str, by: int) -> str:
        return "(" + mark + self.name + str(by) + ")"


def kept_values() -> None:
    n = 1
    add = partial(scale, n)
    n = 10
    print(add(5), n)
    makers = [partial(scale, i) for i in range(3)]
    print([make(7) for make in makers])


def main() -> None:
    Shape("s").both()
    Round("r").both()
    kept_values()
    plain()
    getters()


if __name__ == "__main__":
    main()
