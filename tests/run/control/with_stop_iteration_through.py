from collections.abc import Generator
from contextlib import contextmanager


@contextmanager
def logged(name: str) -> Generator[None]:
    print("start", name)
    try:
        yield
    finally:
        print("end", name)


@contextmanager
def doubled(name: str) -> Generator[None]:
    with logged(name + "1"), logged(name + "2"):
        yield


@contextmanager
def renamed() -> Generator[None]:
    try:
        yield
    except StopIteration:
        raise RuntimeError("empty") from None


def product(items: list[int]) -> int:
    it = iter(items)
    try:
        with logged("pair"):
            first = next(it)
            return first * next(it)
    except StopIteration:
        return -1
    except RuntimeError as e:
        print("RuntimeError", e)
        return -2


def main() -> None:
    print(product([3, 4]))
    print(product([3]))
    try:
        with doubled("d"):
            raise StopIteration("out")
    except StopIteration as e:
        print("stopped", e)
    try:
        with renamed():
            raise StopIteration
    except RuntimeError as e:
        print("renamed", e)


if __name__ == "__main__":
    main()
