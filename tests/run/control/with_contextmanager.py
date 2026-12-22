from collections.abc import Generator
from contextlib import contextmanager


@contextmanager
def tagged(tag: str) -> Generator[str]:
    print("<" + tag + ">")
    yield tag.upper()
    print("</" + tag + ">")


@contextmanager
def quiet(label: str) -> Generator[None]:
    print("start", label)
    try:
        yield
    except ValueError:
        print("swallowed", label)
    print("end", label)


@contextmanager
def checked(items: list[int]) -> Generator[int]:
    try:
        yield len(items)
    except KeyError:
        print("key error seen")
        raise


def run(n: int) -> int:
    with tagged("a") as t:
        print(t)
        if n == 1:
            return 10
    return 0


def swallow() -> None:
    with quiet("x"):
        print("body")
        raise ValueError("lost")
    print("after")


def passes() -> None:
    with quiet("y"):
        print("fine")


def keyed() -> None:
    try:
        with checked([1, 2]) as n:
            print(n)
            raise KeyError("k")
    except KeyError:
        print("outer")


def loop() -> None:
    for i in range(3):
        with tagged("l") as t:
            if i == 0:
                continue
            print(t, i)


def nested() -> None:
    with tagged("p") as p, tagged("q") as q:
        print(p, q)


def main() -> None:
    print(run(1))
    print(run(0))
    swallow()
    passes()
    keyed()
    loop()
    nested()


if __name__ == "__main__":
    main()
