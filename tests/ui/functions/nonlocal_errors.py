from collections.abc import Callable

total = 0


def at_top() -> int:
    nonlocal total
    return total


def not_enclosing() -> None:
    def inner() -> None:
        nonlocal total
        total += 1

    inner()


def parameter_and_nonlocal() -> None:
    def inner(x: int) -> None:
        nonlocal x
        x += 1

    inner(1)


def shared_state() -> list[Callable[[], int]]:
    n = 0

    def inc() -> int:
        nonlocal n
        n += 1
        return n

    def get() -> int:
        return n

    return [inc, get]


def made_twice() -> list[Callable[[], int]]:
    n = 0

    def inc() -> int:
        nonlocal n
        n += 1
        return n

    return [inc, inc]


def used_after() -> Callable[[], int]:
    n = 0

    def inc() -> int:
        nonlocal n
        n += 1
        return n

    f = inc
    print(n)
    return f


def made_in_a_loop(count: int) -> list[Callable[[], int]]:
    n = 0
    out: list[Callable[[], int]] = []

    def inc() -> int:
        nonlocal n
        n += 1
        return n

    for _ in range(count):
        out.append(inc)
    return out


def main() -> None:
    print(at_top())
    not_enclosing()
    parameter_and_nonlocal()
    print(len(shared_state()), len(made_twice()), used_after()(), len(made_in_a_loop(2)))


if __name__ == "__main__":
    main()
