from collections.abc import Iterator


def each(xs: list[str]) -> Iterator[str]:
    for x in xs:
        yield x


def kept() -> None:
    held = [each(["a"])]
    print(each(["a"]), held)


def bare() -> Iterator[int]:
    yield


def wrong() -> Iterator[int]:
    yield "a"


def answers() -> Iterator[int]:
    yield 1
    return 2


def plain() -> int:
    yield 1


def main() -> None:
    pass


if __name__ == "__main__":
    main()
