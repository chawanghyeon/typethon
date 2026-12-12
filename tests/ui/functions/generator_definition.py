from collections.abc import Iterator


def sent(n: int) -> Iterator[int]:
    x = yield n
    print(x)


def bare() -> Iterator[int]:
    yield


def wrong_item() -> Iterator[int]:
    yield "one"


def walk(n: int) -> Iterator[int]:
    if n > 0:
        yield n
        yield from walk(n - 1)


def ping(n: int) -> Iterator[int]:
    yield n
    for p in pong(n):
        yield p


def pong(n: int) -> Iterator[int]:
    yield from ping(n)


def main() -> None:
    pass


if __name__ == "__main__":
    main()
