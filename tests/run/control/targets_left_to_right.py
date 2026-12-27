from dataclasses import dataclass, field

N = 0
SLOTS: list[int] = [0, 0, 0]


@dataclass
class Box:
    size: int = 0
    items: list[int] = field(default_factory=list)


def halves(n: int) -> tuple[int, int]:
    return n // 2, n - n // 2


def move(to: int) -> None:
    global N, SLOTS
    N, SLOTS[N] = to, 9


def start(size: int) -> None:
    global N
    N, (a, b) = 7, list(range(size))
    print(a, b)


def places() -> None:
    a = 2
    xs = [0, 0, 0]
    (a, b), xs[a] = (0, 5), 9
    print(a, b, xs)
    table: dict[int, str] = {}
    (a, b), table[b] = halves(7), "seven"
    print(a, b, table)
    (a, b), a = (1, 2), 3  # noqa: PLW0128
    print(a, b)
    box = Box()
    (box.size, b), box.items = (4, 5), []
    print(box, b)


def failed() -> None:
    row = [1, 2, 3]
    a, b, c = 0, 0, 0
    try:
        (a, b), c = row, 7
    except ValueError as e:
        print(e)
    print(a, b, c)
    last = -1
    rows: list[tuple[list[int], int]] = [([1, 2], 10), ([3], 20)]
    try:
        for (a, b), last in rows:
            print(a, b, last)
    except ValueError as e:
        print(e)
    print(a, b, last)


def main() -> None:
    places()
    failed()
    move(2)
    print(N, SLOTS)
    try:
        start(1)
    except ValueError as e:
        print(e, N)


if __name__ == "__main__":
    main()
