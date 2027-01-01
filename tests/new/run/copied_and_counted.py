from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def first(xs: list[T]) -> T:
    return xs[0]


def use(f: Callable[[list[int]], int]) -> int:
    return f([4, 5])


def rows() -> dict[str, list[int]]:
    return {"a": [1]}


def main() -> None:
    d = {"a": 1}
    e = dict(d)
    e["b"] = 2
    print(d, e, dict({"c": 3}))
    print(dict(rows()), dict(d, c=4))
    f: dict[str, int | None] = dict(d)
    f["n"] = None
    print(f, dict(zip(["a"], [1])), dict([("q", 1)]), dict({k: 1 for k in "ab"}))
    held = []
    held.append(None)
    held.append("a")
    held.append(None)
    print(held, use(first))
    t = (1, 2, 1)
    print(t.count(1), t.index(2), (1, 2).index(2))
    print((1, "a").count(1))
    top = [1, 2]
    below = [[3, 4], [5, 6]]
    for column in zip(*[top, *below]):
        print(column)


if __name__ == "__main__":
    main()
