import copy
from collections.abc import Callable, Iterable
from heapq import heappush
from typing import Literal, NewType, TypeVar

from typethon import inout, own

T = TypeVar("T")
Kind = Literal["a", "b"]
UserId = NewType("UserId", int)


def push(xs: inout[list[T]], x: own[T]) -> None:
    xs.append(x)


def put(x: own[T], xs: inout[list[T]]) -> None:
    xs.append(x)


def extend(xs: inout[list[T]], more: own[list[T]]) -> None:
    xs.extend(copy.deepcopy(more))


def drop_all(xs: inout[list[T]], more: Iterable[T]) -> None:
    for x in more:
        if x in xs:
            xs.remove(x)


def place(xs: list[T], x: T) -> int:
    return xs.index(x) if x in xs else -1


def applied(f: Callable[[T], int], x: T) -> int:
    return f(x)


def ranked(xs: inout[list[T]], x: own[T], f: Callable[[T], int]) -> int:
    xs.append(x)
    return f(xs[-1])


def offer(xs: inout[list[T]], x: own[T | None]) -> None:
    if x is not None:
        xs.append(x)


def rank(kind: Kind) -> int:
    match kind:
        case "a":
            return 1
        case "b":
            return 2


def size(text: str) -> int:
    return len(text)


def main() -> None:
    kinds: list[Kind] = ["a"]
    push(kinds, "b")
    put("a", kinds)
    extend(kinds, ["b", "a"])  # type: ignore
    many = len(kinds) > 9
    push(kinds, "a" if many else "b")
    print(kinds, [rank(kind) for kind in kinds])
    text = "B".lower()
    print(place(kinds, text), place(kinds, "z"), place([text], kinds[0]))  # type: ignore
    print(applied(rank, "b"), applied(rank, kinds[0]), applied(size, kinds[0]))
    texts = ["x"]
    push(texts, kinds[1])
    print(texts)
    ids = [UserId(4)]
    push(ids, UserId(5))
    print(ids, place(ids, 5))  # type: ignore
    queue: list[tuple[int, Kind]] = [(3, "a")]
    heappush(queue, (size(text), "b"))
    print(queue)
    print(ranked(kinds, "b", lambda kind: rank(kind) + 1))
    offer(kinds, "b" if many else "a")
    drop_all(kinds, ("a", "b"))
    drop_all(kinds, {"b"})
    print(kinds)


if __name__ == "__main__":
    main()
