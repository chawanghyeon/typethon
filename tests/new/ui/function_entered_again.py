from collections.abc import Callable

HOOKS: list[Callable[[int], int]] = []


def make() -> Callable[[int], int]:
    items: list[int] = []

    def add(n: int) -> int:
        for x in items:
            if n > 0:
                HOOKS[0](n - 1)
        items.append(n)
        return len(items)

    return add


def main() -> None:
    global HOOKS
    HOOKS.append(make())
    HOOKS[0](0)
    print(HOOKS[0](3))


if __name__ == "__main__":
    main()
