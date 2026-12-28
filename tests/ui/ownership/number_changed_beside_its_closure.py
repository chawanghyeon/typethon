from collections.abc import Callable, Iterator


def both(read: Callable[[], int], change: Callable[[], None]) -> int:
    first = read()
    change()
    return read() - first


def shown(read: Callable[[], int], made: int) -> str:
    return f"{read()} beside {made}"


def steps(read: Callable[[], int]) -> Iterator[int]:
    yield read()
    yield read()


def two_functions() -> None:
    n = 0

    def bump() -> None:
        nonlocal n
        n += 1

    def count() -> int:
        return n

    print(both(count, bump), n)


def later_argument() -> None:
    n = 0

    def bump() -> int:
        nonlocal n
        n += 1
        return n

    print(shown(lambda: n * 10, bump()))


def assigned_beside() -> None:
    level = 5
    print(shown(lambda: level, (level := level + 1)))


def kept_by_an_iterator() -> None:
    ready = 1
    it = steps(lambda: ready)
    print(next(it))
    ready = 2
    print(next(it))


def main() -> None:
    two_functions()
    later_argument()
    assigned_beside()
    kept_by_an_iterator()


if __name__ == "__main__":
    main()
