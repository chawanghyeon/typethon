from collections.abc import Callable

from typethon import inout

HANDLERS: list[Callable[[int], int]] = []
STEPS: list[Callable[[inout[list[int]], int], int]] = []


def counted(cells: inout[list[int]], depth: int) -> int:
    total = 0
    for cell in cells:
        if depth > 0:
            total += HANDLERS[0](depth - 1)
        total += cell
    cells.append(total)
    return total


def growing() -> Callable[[int], int]:
    cells = [1, 2]

    def run(depth: int) -> int:
        return STEPS[0](cells, depth)

    return run


def main() -> None:
    global HANDLERS, STEPS
    HANDLERS.append(growing())
    STEPS.append(counted)
    print(HANDLERS[0](1))


if __name__ == "__main__":
    main()
