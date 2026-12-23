from collections.abc import Callable, Iterator


def both(f: Callable[[], int], s: str) -> int:
    n = f()
    print(s)
    return n


def relay(f: Callable[[], int], s: str) -> int:
    return both(f, s)


def steps(f: Callable[[], int]) -> Iterator[int]:
    yield f()
    yield f()


def passed_on() -> None:
    s = "a"

    def longer() -> int:
        nonlocal s
        s += "b" * 60
        return 1

    print(relay(longer, s))


def kept_by_an_iterator() -> None:
    s = "a"

    def longer() -> int:
        nonlocal s
        s += "b" * 60
        return 1

    it = steps(longer)
    print(next(it))
    print(s)
    print(next(it))


def main() -> None:
    passed_on()
    kept_by_an_iterator()


if __name__ == "__main__":
    main()
