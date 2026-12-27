from collections.abc import Generator, Iterator

COUNT = 1
TEXT = "a"
LOG: list[int] = [0]


def counted() -> Generator[int, None, int]:
    global COUNT
    COUNT += 10
    yield COUNT
    COUNT += 100
    return 5


def lettered() -> Generator[int, None, str]:
    global TEXT
    TEXT += "b"
    yield len(TEXT)
    TEXT = "c"
    return "d"


def logged(n: int) -> Generator[int, None, list[int]]:
    for i in range(n):  # noqa: UP028
        yield i
    return [n]


def added() -> Iterator[int]:
    global COUNT, TEXT, LOG
    COUNT += yield from counted()
    yield COUNT
    for _ in range(2):
        TEXT += yield from lettered()
    yield len(TEXT)
    LOG += yield from logged(2)
    total = 3
    total *= yield from counted()
    yield total


def main() -> None:
    print(list(added()))
    print(COUNT, TEXT, LOG)
    for n in added():
        print("first", n)
        break
    print(COUNT, TEXT)


if __name__ == "__main__":
    main()
