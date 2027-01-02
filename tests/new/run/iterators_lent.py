import math
from collections.abc import Iterable, Iterator


def loud() -> Iterator[int]:
    try:
        for n in range(3):
            print("step", n)
            yield n
    finally:
        print("closed")


def one(xs: Iterable[int]) -> int:
    for x in xs:
        return x
    return -1


def outer(xs: Iterable[int]) -> int:
    return one(xs) + one(xs)


def mixed(xs: Iterable[int | str]) -> list[str]:
    return [str(x) for x in xs]


def main() -> None:
    it = loud()
    print(one(it), one(it))
    print("between")
    print(list(it))
    print(outer(loud()))
    print(outer([5, 6]))
    print(math.fsum(loud()), math.prod(x + 1 for x in loud()))
    it = loud()
    print(mixed(it))
    for n in [1, 2]:
        print(one(k * n for k in loud()))


if __name__ == "__main__":
    main()
