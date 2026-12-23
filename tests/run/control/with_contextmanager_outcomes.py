from collections.abc import Generator
from contextlib import contextmanager


@contextmanager
def quiet(label: str) -> Generator[None]:
    try:
        yield
    except ValueError as e:
        print("swallowed", label, e)


@contextmanager
def guard(ok: bool) -> Generator[None]:
    try:
        yield
    except ValueError:
        if ok:
            print("ignored")
            return
        raise


@contextmanager
def through(label: str) -> Generator[str]:
    with quiet(label):
        yield label * 2
    print("left", label)


@contextmanager
def twice_removed(label: str) -> Generator[str]:
    with through(label) as inner:
        yield inner + "!"


@contextmanager
def retry() -> Generator[list[int]]:
    for i in range(2):
        try:
            yield [i, i]
        except ValueError:
            print("again")


def main() -> None:
    with guard(True):
        raise ValueError("x")
    print("after")
    try:
        with guard(False):
            raise ValueError("y")
    except ValueError as e:
        print("raised", e)
    with through("t") as t:
        print(t)
        raise ValueError("z")
    with twice_removed("u") as u:
        print(u)
        raise ValueError("w")
    try:
        with twice_removed("v") as v:
            print(v)
            raise KeyError("k")
    except KeyError as e:
        print("key", e)
    try:
        with retry() as xs:
            print(xs)
            raise ValueError("again")
    except RuntimeError as e:
        print(e)


if __name__ == "__main__":
    main()
