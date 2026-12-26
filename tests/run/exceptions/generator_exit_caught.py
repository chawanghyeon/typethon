from collections.abc import Iterator

from typethon import inout


def steps(n: int) -> Iterator[int]:
    try:
        for i in range(n):
            yield i * 10
    except BaseException as e:
        print("undo", type(e).__name__, repr(e), str(e) == "")
        raise
    print("all")


def named(n: int) -> Iterator[int]:
    try:
        yield n
    except ValueError:
        print("no")
    except GeneratorExit:
        print("closed", n)


def bare() -> Iterator[int]:
    n = 0
    while n < 3:
        try:
            yield n
        except Exception:
            print("not this")
        except BaseException:
            print("bare", n)
            n = 9
        n += 1


def inner() -> Iterator[int]:
    try:
        yield from steps(3)
    except BaseException as e:
        print("outer", type(e).__name__)
        raise


def left(xs: inout[list[int]]) -> int:
    for i in steps(5):
        xs.append(i)
        if i == 1:
            return i
    return -1


def main() -> None:
    it = steps(3)
    print(next(it))
    del it
    print("closed")
    print([i for i in steps(2)])
    xs: list[int] = []
    print(left(xs), xs)
    one = named(4)
    print(next(one))
    del one
    three = bare()
    print(next(three), next(three))
    del three
    four = inner()
    print(next(four))
    del four
    try:
        raise GeneratorExit("mine")
    except GeneratorExit as e:
        print(e, isinstance(e, BaseException), isinstance(e, Exception))


if __name__ == "__main__":
    main()
