from collections.abc import Generator, Iterator


def tick(n: int) -> Generator[int, None, int]:
    yield n
    return n


def plain(n: int) -> Iterator[int]:
    yield n


def numbers() -> list[int]:
    return [1, 2]


def inside() -> Iterator[int]:
    print((yield from tick(1)) + 1)


def nothing() -> Iterator[int]:
    x = yield from plain(1)
    print(x)


def from_list() -> Iterator[int]:
    x = yield from numbers()
    print(x)


def main() -> None:
    pass


if __name__ == "__main__":
    main()
