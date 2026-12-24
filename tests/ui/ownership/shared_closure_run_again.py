from collections.abc import Callable

HANDLERS: list[Callable[[int], None]] = []


def make() -> Callable[[int], None]:
    items = [[1], [2]]

    def run(depth: int) -> None:
        for x in items:
            if depth > 0:
                HANDLERS[0](depth - 1)
            print(depth, x)
        items.clear()

    return run


def main() -> None:
    global HANDLERS
    HANDLERS.append(make())
    HANDLERS[0](1)


if __name__ == "__main__":
    main()
