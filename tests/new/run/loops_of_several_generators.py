from collections.abc import Callable


class Page:
    def __init__(self, name: str) -> None:
        super().__init__()
        self.name: str = name

    @property
    def title(self) -> str:
        return self.name.title()


class Cover(Page):
    @property
    def title(self) -> str:
        return "* " + super().title


def seen(rows: list[list[int]], wanted: int) -> str:
    for cell in (x * 2 for row in rows for x in row if x != 0):
        if cell == 4:
            continue
        if cell == wanted:
            break
        print("cell", cell)
    else:
        return "not found"
    return "found"


def tried(n: int) -> bool:
    print("try", n)
    return n == 2


def noted(x: int, log: Callable[[int], bool]) -> bool:
    return log(x)


def main() -> None:
    rows = [[1, 2, 0], [], [3, 4], [5]]
    print(any(x > 3 for row in rows for x in row), all(x < 5 for row in rows for x in row))
    print(any(noted(x, tried) for row in rows for x in row))
    print(next(x for row in rows for x in row if x > 2), next((x for row in rows for x in row if x > 9), -1))
    print(seen(rows, 6), seen(rows, 7))
    hello = lambda: "hello"
    print(hello(), list(filter(None, [0, 1, None, 2])))
    print(Cover("first page").title)
    empty: set[int] = set([])
    print(len(empty), [[None, 1], [2, 3]])
    for a, b in ((x, y) for x in range(3) for y in range(x)):
        print(a, b)


if __name__ == "__main__":
    main()
