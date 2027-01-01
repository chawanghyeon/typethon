from collections.abc import Callable

HANDLERS: list[Callable[[int], int]] = []


def added(n: int) -> Callable[[int], int]:
    return lambda x: x + n


def through(stages: list[Callable[[int], int]], x: int) -> int:
    for stage in stages:
        x = stage(x)
    return x


def by_name(stages: dict[str, Callable[[int], int]], x: int) -> list[str]:
    shown = [f"{name}:{stage(x)}" for name, stage in stages.items()]
    for name, stage in stages.items():
        shown.append(f"{name}={stage(stage(x))}")
    return shown


def emptied(x: int) -> int:
    global HANDLERS
    for handler in HANDLERS.copy():
        x = handler(x)
        HANDLERS.clear()
    return x


def kept(stages: list[Callable[[int], int]]) -> Callable[[int], int]:
    last = added(0)
    for stage in stages:
        last = stage
    return last


def main() -> None:
    global HANDLERS
    stages: list[Callable[[int], int]] = [added(1), added(20), lambda x: x * 2]
    print(through(stages, 3), through([added(5)], 1), kept(stages)(7))
    print(by_name({"a": added(1), "b": added(2)}, 10))
    HANDLERS.extend([added(100), added(200)])
    print(emptied(1), len(HANDLERS))


if __name__ == "__main__":
    main()
