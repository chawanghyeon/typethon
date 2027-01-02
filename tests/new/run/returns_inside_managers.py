import contextlib
from collections.abc import Iterator
from contextlib import contextmanager, suppress


@contextmanager
def timed(name: str) -> Iterator[None]:
    print("start", name)
    try:
        yield
    except ValueError:
        print("saw")
        raise
    finally:
        print("stop", name)


@contextmanager
def outer() -> Iterator[int]:
    with timed("inner"), open("/dev/null") as f:
        yield len(f.read())


def one() -> int:
    with timed("one"):
        return 1


def two() -> int:
    with outer() as n:
        return n + int("7")


def three(text: str) -> int:
    with contextlib.suppress(ValueError):
        return int(text)
    return -1


def main() -> None:
    print(one(), two(), three("x"), three("4"))
    try:
        with outer():
            int("z")
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    main()
