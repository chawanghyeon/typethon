from dataclasses import dataclass
from functools import cache, partial, reduce
from operator import add, attrgetter, itemgetter, mul, sub


@dataclass
class Point:
    x: int
    y: int


calls: list[str] = []


@cache
def fib(n: int) -> int:
    global calls
    calls.append(f"fib {n}")
    return n if n < 2 else fib(n - 1) + fib(n - 2)


@cache
def shout(word: str, times: int) -> str:
    global calls
    calls.append(f"shout {word}")
    return word.upper() * times


@cache
def both(flag: bool, n: int) -> float:
    return n / 2 if flag else n * 1.5


def scale(factor: int, n: int) -> int:
    return factor * n


def main() -> None:
    nums = [1, 2, 3, 4]
    print(reduce(add, nums), reduce(mul, nums, 10), reduce(sub, [10, 1, 2]), reduce(add, [7]))
    words = ["pear", "fig", "apple"]
    print(reduce(lambda a, b: a + "/" + b, words), reduce(lambda a, b: a + b, words, ">"))  # type: ignore
    print(reduce(lambda total, w: total + len(w), words, 0), reduce(lambda a, b: [*a, b], [1, 2], [0]))  # type: ignore
    pairs = [(2, "b"), (1, "c"), (3, "a")]
    print(sorted(pairs, key=itemgetter(0)), sorted(pairs, key=itemgetter(1)), max(pairs, key=itemgetter(0)))
    print(sorted(pairs, key=itemgetter(1, 0), reverse=True))
    points = [Point(2, 9), Point(1, 5), Point(3, 7)]
    points.sort(key=attrgetter("y"))
    print([p.x for p in points], max(points, key=attrgetter("x")).y, min(points, key=attrgetter("x", "y")).x)
    empty: list[int] = []
    try:
        reduce(add, empty)
    except TypeError as e:
        print(e)
    print(fib(30), fib(30), len(calls))
    print(shout("ab", 2), shout("ab", 2), shout("cd", 1), calls[-2:])
    print(both(True, 3), both(False, 3), both(True, 3))
    print(sorted([3, 1, 2], key=partial(scale, 2)), list(map(partial(scale, -1), [1, 2])))


if __name__ == "__main__":
    main()
