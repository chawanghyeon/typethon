from collections.abc import Callable

from typethon import inout

HANDLERS: list[Callable[[int], int]] = []


def shrinking() -> Callable[[int], int]:
    cells = [1, 2, 3, 4]

    def run(depth: int) -> int:
        nonlocal cells
        total = 0
        try:
            for i in range(len(cells)):
                if i == 1 and depth > 0:
                    total += HANDLERS[0](depth - 1)
                cells[i] = cells[i] + 10
                total += cells[i]
        except IndexError as e:
            print("stopped", depth, total, e)
        cells = [depth, depth]
        return total

    return run


def last(cells: inout[list[int]], depth: int) -> int:
    n = len(cells)
    if n < 3:
        return -1
    if depth > 0:
        print("inner", HANDLERS[1](depth - 1))
    try:
        return cells[2]
    except IndexError as e:
        print("last", depth, e)
        return -2
    finally:
        cells.pop()


def popping() -> Callable[[int], int]:
    cells = [5, 6, 7]

    def run(depth: int) -> int:
        return last(cells, depth)

    return run


def main() -> None:
    global HANDLERS
    HANDLERS.append(shrinking())
    HANDLERS.append(popping())
    print(HANDLERS[0](1))
    print(HANDLERS[0](2))
    print(HANDLERS[1](1))
    print(HANDLERS[1](1))


if __name__ == "__main__":
    main()
