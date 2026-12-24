from collections.abc import Callable, Iterator
from typing import TypeVar

T = TypeVar("T")


def joined(*parts: list[T]) -> int:
    count = 0
    for part in parts:
        count += len(part)
    return count


def turns(*parts: list[T], key: Callable[[T], int]) -> Iterator[int]:
    for part in parts:
        for item in part:
            yield key(item)


def held(*items: T) -> int:
    return len(items)


def shown(*items: T) -> str:
    return " ".join(str(item) for item in items)


def named(**given: T) -> str:
    return ",".join(f"{name}={value}" for name, value in given.items())


def applied(f: Callable[[T], str], *items: T) -> list[str]:
    return [f(item) for item in items]


def handed(*items: T) -> str:
    return shown(*items)


def main() -> None:
    ones, twos = [1, 2], [3]
    print(joined(ones, twos), joined(["a"], ["b", "c"]), joined([], [1]))
    print(list(turns([1, 2], [3], key=lambda n: n * 10)), list(turns(["aa", "b"], key=len)))
    print(held(1, 2, 3), held("a"), held([1, 2], [3]), held([n * 2 for n in range(3)], sorted([2, 1])))
    print(shown(1, 2), shown("x", "y"), handed(1.5, 2.5))
    many = ("p", "q", "r")
    print(shown(*many), shown("o", *many))
    print(named(a=1, b=2), named(name="x"))
    more = {"c": 3}
    print(named(a=1, **more))
    print(applied(lambda n: f"<{n}>", 1, 2), applied(str.upper, "a", "b"))


if __name__ == "__main__":
    main()
