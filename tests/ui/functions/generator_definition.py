from collections.abc import Iterator


def sent(n: int) -> Iterator[int]:
    x = yield n
    print(x)


def bare() -> Iterator[int]:
    yield


def wrong_item() -> Iterator[int]:
    yield "one"


def main() -> None:
    pass


if __name__ == "__main__":
    main()
