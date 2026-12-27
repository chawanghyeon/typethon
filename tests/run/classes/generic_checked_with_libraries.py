from collections import OrderedDict, deque
from collections.abc import Callable
from typing import Generic, Protocol, Self, TypeVar

from typethon import borrow, inout, own

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")


class Sized(Protocol):
    def size(self) -> int: ...


class Bag:
    def size(self) -> int:
        return 2


class Lru(Generic[K, V]):
    def __init__(self, limit: int) -> None:
        self.limit: int = limit
        self.held: OrderedDict[K, V] = OrderedDict()

    def put(self: inout[Self], key: own[K], value: own[V]) -> None:
        self.held[key] = value
        while len(self.held) > self.limit:
            self.held.popitem(last=False)

    def get(self: inout[Self], key: K) -> borrow[V | None]:
        if key in self.held:
            self.held.move_to_end(key)
        return self.held.get(key)


class Line(Generic[T]):
    def __init__(self) -> None:
        self.waiting: deque[T] = deque()

    def join(self: inout[Self], x: own[T]) -> None:
        self.waiting.append(x)

    def serve(self: inout[Self]) -> T:
        return self.waiting.popleft()


def widest(xs: list[T], size: Callable[[T], int]) -> borrow[T]:
    at = 0
    for i, x in enumerate(xs):
        if size(x) > size(xs[at]):
            at = i
    return xs[at]


def length(xs: list[int]) -> int:
    return len(xs)


def total(x: Sized) -> int:
    def twice() -> int:
        return x.size() * 2

    return twice()


def main() -> None:
    lru: Lru[str, list[int]] = Lru(2)
    lru.put("a", [1])
    lru.put("b", [2])
    print(lru.get("a"))
    print(lru.get("z"))
    lru.put("c", [3])
    print(lru.get("b"))
    print(lru.get("a"))
    line: Line[list[int]] = Line()
    line.join([1])
    rows = [[1], [2, 3]]
    longest = widest(rows, length)
    print(line.serve(), longest, total(Bag()))


if __name__ == "__main__":
    main()
