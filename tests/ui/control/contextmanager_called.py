from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def tagged(tag: str) -> Iterator[str]:
    yield tag


def main() -> None:
    t = tagged("a")
    print(next(t))


if __name__ == "__main__":
    main()
