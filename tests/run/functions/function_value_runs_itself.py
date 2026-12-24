from collections.abc import Callable

HANDLERS: list[Callable[[int], int]] = []


def make() -> Callable[[int], int]:
    seen: list[int] = []

    def run(depth: int) -> int:
        seen.append(depth)
        if depth > 0:
            print("inner", HANDLERS[0](depth - 1))
        seen.append(depth * 10)
        for x in seen:
            print(depth, x)
        return len(seen)

    return run


def main() -> None:
    global HANDLERS
    HANDLERS.append(make())
    print(HANDLERS[0](2))


if __name__ == "__main__":
    main()
