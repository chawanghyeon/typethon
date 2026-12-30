from collections.abc import Callable

HOOKS: list[Callable[[int], int]] = []


def walk(xs: list[int], n: int) -> int:
    total = 0
    for x in xs:
        if n > 0:
            HOOKS[0](n - 1)
        total += x
    return total


def make() -> Callable[[int], int]:
    items = [1, 2]

    def add(n: int) -> int:
        total = walk(items, n)
        items.append(n)
        return total

    return add


def main() -> None:
    global HOOKS
    HOOKS.append(make())
    print(HOOKS[0](1))


if __name__ == "__main__":
    main()
