from collections.abc import Callable


def make(count: int) -> list[Callable[[], int]]:
    out: list[Callable[[], int]] = []
    for i in range(count):
        out.append(lambda: i)
    return out


def reassigned(n: int) -> Callable[[], int]:
    step = n
    step = step + 1
    return lambda: step


def main() -> None:
    print([f() for f in make(3)], reassigned(1)())


if __name__ == "__main__":
    main()
