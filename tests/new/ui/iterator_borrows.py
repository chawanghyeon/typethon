from collections.abc import Iterator


def each(xs: list[str]) -> Iterator[str]:
    for x in xs:
        yield x


def closing(xs: list[str]) -> Iterator[str]:
    try:
        for x in xs:
            yield x
    finally:
        print(len(xs))


def named() -> None:
    xs = ["a", "b"]
    it = each(xs)
    print(next(it))
    xs.append("c")
    print(next(it))


def closed_later() -> None:
    xs = ["a", "b"]
    it = closing(xs)
    print(next(it))
    xs.append("c")


def looped() -> None:
    xs = ["a", "b"]
    for x in each(xs):
        xs.append(x)


def read_late() -> None:
    n = 1
    more = (k + n for k in range(3))
    n = 5
    print(next(more), n)


def finished() -> None:
    xs = ["a"]
    it = each(xs)
    print(next(it))
    xs.append("b")


def deleted() -> None:
    words = ["a"]
    del words
    print(words)


def main() -> None:
    pass


if __name__ == "__main__":
    main()
