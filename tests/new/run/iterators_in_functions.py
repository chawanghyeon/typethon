from collections.abc import Iterable, Iterator
from dataclasses import dataclass


@dataclass
class Item:
    name: str
    size: int


def total(xs: Iterable[Item]) -> int:
    return sum(x.size for x in xs)


def twice(xs: Iterable[int]) -> list[int]:
    return [x for x in xs] + [x for x in xs]


def chain2(xs: Iterable[int], ys: Iterable[int]) -> Iterator[int]:
    yield from xs
    yield from ys


def passes_on(xs: Iterable[int]) -> int:
    return inner(xs, 1)


def inner(xs: Iterable[int], more: int) -> int:
    best = more
    for x in xs:
        best = max(best, x)
    return best


def fails() -> Iterator[int]:
    yield 1
    raise ValueError("stop here")


def each(items: list[Item]) -> Iterator[int]:
    for item in items:
        yield item.size


def summed(xs: Iterable[float]) -> float:
    for x in xs:
        return x + sum(xs, 0.0)
    return 0.0


def main() -> None:
    items = [Item("a", 1), Item("bb", 2)]
    print(total(Item(i.name, i.size) for i in items if i.size > 1), total(items))
    print(twice(range(2)), twice(x for x in [1, 2]), twice([3]))
    print(list(chain2((n for n in range(2)), [7, 8])), list(chain2([1], map(len, ["abc"]))))
    print(passes_on(each(items)), passes_on([4, 5]), inner(more=9, xs=each(items)))
    try:
        print(inner(fails(), 0))
    except ValueError as error:
        print(error)
    it = each(items)
    print(next(it), inner(it, 0), next(it, -1))
    print(summed(y / 2 for y in each(items)))
    print(", ".join(str(n) for n in chain2(filter(None, [0, 1]), zip_sizes([1, 2], [3, 4]))))


def zip_sizes(a: list[int], b: list[int]) -> Iterator[int]:
    for x, y in zip(a, b):
        yield x + y


if __name__ == "__main__":
    main()
