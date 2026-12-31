from collections.abc import Callable
from typing import Literal

HANDLERS: list[Callable[[int], str]] = []


def make() -> Callable[[int], str]:
    mode: Literal["new", "used"] = "new"

    def run(depth: int) -> str:
        nonlocal mode
        if mode == "used":
            return "again"
        mode = "new"
        if depth > 0:
            print(HANDLERS[0](depth - 1))
        else:
            mode = "used"
        match mode:
            case "new":
                return "first"
            case "used":
                return "x"

    return run


def other() -> Callable[[int], str]:
    mode: Literal["new", "used"] = "new"

    def run(depth: int) -> str:
        nonlocal mode
        if mode == "used":
            return "again"
        if depth > 0:
            print(HANDLERS[1](depth - 1))
        if depth == 0:
            mode = "used"
            return "zero"
        match mode:
            case "new":
                return "first"

    return run


def main() -> None:
    global HANDLERS
    HANDLERS.append(make())
    HANDLERS.append(other())
    print(HANDLERS[0](1))
    print(HANDLERS[1](1))


if __name__ == "__main__":
    main()
