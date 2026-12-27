from collections.abc import Iterator


def part(name: str, n: int) -> Iterator[int]:
    try:
        for i in range(n):  # noqa: UP028
            yield i
    finally:
        print("close", name)


def left_by_return() -> int:
    for x, y in zip(part("d", 3), part("e", 3), strict=False):
        if x == 1:
            return x + y
    return -1


def ended(stop: int) -> None:
    for x, y in zip(part("f", 2), part("g", 3), strict=False):
        print(x, y)
        if x == stop:
            break
    else:
        print("else")
    for i, (x, y) in enumerate(zip(part("h", 1), part("i", 3), strict=False)):
        print(i, x, y)
    else:  # noqa: PLW0120
        print("else")
    for x, y in zip(part("j", 1), part("k", 1), strict=True):
        print(x, y)
    else:  # noqa: PLW0120
        print("else")


def rounds() -> None:
    for n in range(2):
        for x, y in zip(part("l", 1), part("m", 2), strict=False):
            print(n, x, y)
        else:  # noqa: PLW0120
            print("again")
            continue


def main() -> None:
    for x, y, z in zip(part("a", 3), part("b", 3), part("c", 3), strict=False):
        print(x, y, z)
        break
    print("after break")
    print(left_by_return())
    ended(0)
    ended(5)
    rounds()


if __name__ == "__main__":
    main()
