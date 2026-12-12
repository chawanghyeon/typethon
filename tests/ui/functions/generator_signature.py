from collections.abc import Iterator


def nothing() -> Iterator[None]:
    yield None


def takes(it: Iterator[int]) -> int:
    return 0


def main() -> None:
    pass


if __name__ == "__main__":
    main()
