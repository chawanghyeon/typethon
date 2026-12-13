from collections.abc import Callable, Iterator
from typethon import inout


def apply(f: Callable[[int], int], xs: inout[list[int]]) -> int:
    xs.append(1)
    return f(0)


def mapped(f: Callable[[int], int], xs: list[int]) -> Iterator[int]:
    for x in xs:
        yield f(x)


def changed_while_an_iterator_keeps_it() -> None:
    offset = [10]
    xs = [1, 2, 3]
    it = mapped(lambda v: v + offset[0], xs)
    print(next(it))
    offset.append(1)
    print(next(it))


def passed_with_its_capture() -> None:
    xs = [1, 2]

    def first(n: int) -> int:
        return xs[n]

    print(apply(first, xs))


def lambda_with_its_capture() -> None:
    xs = [1, 2]
    print(apply(lambda n: n + len(xs), xs))


def changes_its_capture() -> None:
    xs = [1, 2]

    def grow(n: int) -> int:
        xs.append(n)
        return n

    print(grow(3))


def main() -> None:
    passed_with_its_capture()
    lambda_with_its_capture()
    changes_its_capture()
    changed_while_an_iterator_keeps_it()


if __name__ == "__main__":
    main()
