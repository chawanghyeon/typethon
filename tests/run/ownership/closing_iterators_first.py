from collections.abc import Iterator


def watch(xs: list[int]) -> Iterator[int]:
    try:
        for x in xs:
            yield x
    finally:
        print("left", xs)


def through(xs: list[int]) -> Iterator[int]:
    for x in watch(xs):
        yield x * 10


def plain(xs: list[int]) -> Iterator[int]:
    for x in xs:
        yield x


def loop_left_early() -> None:
    for x in watch([1, 2, 3]):
        print(x)
        break
    print("after the loop")


def temporary() -> None:
    first = next(watch([4, 5]))
    print(first)


def named() -> None:
    xs = [6, 7]
    it = watch(xs)
    print(next(it))


def zipped() -> None:
    for x, n in zip(watch([1, 2, 3]), range(5), strict=False):
        print(x, n)
        if n == 1:
            break
    print("after the zip")


def passed_through() -> None:
    for x in through([1, 2]):
        print(x)
        break
    print("after the outer")


def rebound_after_plain() -> None:
    xs = [1, 2]
    it = plain(xs)
    print(next(it))
    xs = [3]
    print(xs)


def main() -> None:
    loop_left_early()
    temporary()
    named()
    zipped()
    passed_through()
    rebound_after_plain()


if __name__ == "__main__":
    main()
