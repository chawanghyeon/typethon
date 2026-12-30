import copy
from copy import deepcopy
from dataclasses import dataclass


class Animal:
    name: str

    def __init__(self, name: str) -> None:
        self.name = name

    def kind(self) -> str:
        return type(self).__name__


class Dog(Animal):
    pass


class Puppy(Dog):
    pass


@dataclass
class P:
    x: int
    ys: list[int]


def show(x: int | str | None) -> str:
    return type(x).__name__


def main() -> None:
    d = {"a": 1, "b": 2}
    print(d.get("a"), d.get("z"), d.get("z", 5), d.pop("a"), d.pop("a", 7))
    d["b"] += 10
    xs = [3, 1, 2]
    xs[0] *= 2
    xs[-1] += 1
    xs.sort(key=lambda x: -x)
    print(d, xs)
    words = ["pear", "fig", "apple"]
    words.sort(key=len, reverse=True)
    print(words)
    a, *b = xs
    *c, e = words
    f, *g, h = [1, 2, 3, 4, 5]
    print(a, b, c, e, f, g, h)
    i, *j = (1, 2, 3)
    print(i, j)
    k, m = "ab"
    n, o = words[:2]
    print(k, m, n, o)
    try:
        p, q = xs
        print(p, q)
    except ValueError as err:
        print(err)
    try:
        p, q, r, s = xs
        print(p, q, r, s)
    except ValueError as err:
        print(err)
    animals: list[Animal] = [Dog("a"), Puppy("b"), Animal("c")]
    for one in animals:
        print(one.name, one.kind(), type(one).__name__, type(one) is Dog, type(one) == Animal, isinstance(one, Dog))
    print(type(animals[0]) is type(animals[1]))
    print(show(1), show("a"), show(None), type(3.5).__name__, type([1]).__name__, type(d).__name__)
    z = P(1, [1, 2])
    y = copy.deepcopy(z)
    y.ys.append(3)
    print(z, y, copy.copy(xs), deepcopy(words))
    merged = {**d, "z": 26, **{"q": 9}}
    print(merged)
    grid = [[0] * 3 for _ in range(2)]
    grid[1][2] += 5
    groups: dict[str, list[int]] = {}
    for v in range(4):
        groups.setdefault("odd" if v % 2 else "even", []).append(v)
    groups["odd"] += [9]
    print(grid, groups)
    try:
        d["none"] += 1
    except KeyError as err:
        print("missing", err)


if __name__ == "__main__":
    main()
