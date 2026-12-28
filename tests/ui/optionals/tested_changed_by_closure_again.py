from collections.abc import Callable
from dataclasses import dataclass

HANDLERS: list[Callable[[int], int]] = []


@dataclass
class Box:
    label: str | None


def whole() -> Callable[[int], int]:
    value: str | None = "first"

    def run(depth: int) -> int:
        nonlocal value
        if value is None:
            return 0
        if depth > 0:
            HANDLERS[0](depth - 1)
        found = len(value)
        value = None
        return found

    return run


def part() -> Callable[[int], int]:
    box = Box("first")

    def run(depth: int) -> int:
        if box.label is None:
            return 0
        if depth > 0:
            HANDLERS[1](depth - 1)
        found = len(box.label)
        box.label = None
        return found

    return run


def kept() -> Callable[[int], int]:
    value: str | None = "first"

    def run(depth: int) -> int:
        nonlocal value
        if value is None:
            return 0
        held = value
        value = None
        if depth > 0:
            HANDLERS[2](depth - 1)
        return len(held)

    return run


def main() -> None:
    global HANDLERS
    HANDLERS.append(whole())
    HANDLERS.append(part())
    HANDLERS.append(kept())
    print(HANDLERS[0](1), HANDLERS[1](1), HANDLERS[2](1))


if __name__ == "__main__":
    main()
