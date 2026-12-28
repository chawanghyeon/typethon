from collections.abc import Callable, Iterator


def run(read: Callable[[], int]) -> int:
    return read()


def shown(made: int, read: Callable[[], int]) -> str:
    return f"{made} beside {read()}"


def steps(read: Callable[[], int], count: int) -> Iterator[int]:
    for _ in range(count):
        yield read()


def main() -> None:
    n = 0

    def bump() -> int:
        nonlocal n
        n += run(lambda: n) + 1
        return n

    def count() -> int:
        return n

    print(shown(bump(), count), shown(run(bump), lambda: n))
    for i in range(3):
        n = run(lambda: n + i)  # noqa: B023
        n += run(count)
    print(n, run(count) + run(bump))
    total = 0
    for x in steps(count, 2):
        total += x
    n = total
    print(list(steps(lambda: n, 2)), run(bump), n)


if __name__ == "__main__":
    main()
