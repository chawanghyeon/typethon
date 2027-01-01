class Shape:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def area(self) -> int:
        return self.n


class Square(Shape):
    def area(self) -> int:
        return self.n * self.n


class Row(Shape):
    def area(self) -> int:
        return -self.n


class Box:
    def __init__(self, n: int) -> None:
        self.shapes: list[Shape] = [Shape(n), Square(n + 1)]
        self.maybe: Square | None = None if n % 2 else Square(n + 9)
        self.row: Row = Row(n)
        self.either: Square | Row = Square(n) if n % 3 else Row(n)
        self.rows: list[Row] = [Row(n), Row(-n)]
        self.table: dict[str, Square] = {"a": Square(n)}

    def pick(self, k: int) -> Shape | None:
        return Square(k)


def several(box: Box, k: int) -> None:
    now: Shape | None = None
    if k == 0:
        now = box.maybe
    elif k == 1:
        now = box.row
    elif k == 2:
        now = box.either
    elif k == 3:
        now = box.rows[1]
    elif k == 4:
        now = box.table["a"]
    elif k == 5:
        now = box.table.get("b")
    elif k == 6:
        now = box.shapes[1]
    elif k == 7:
        now = box.rows[0] if box.row.n > 2 else box.maybe
    print(k, "none" if now is None else str(now.area()))


def solid(box: Box, k: int) -> None:
    now = box.shapes[0]
    if k == 1:
        now = box.row
    elif k == 2:
        now = box.either
    elif k == 3:
        now = box.rows[1]
    elif k == 4:
        now = box.table["a"]
    elif k == 5:
        now = box.rows[0] if box.row.n > 2 else box.table["a"]
    print(k, now.area())
    for row in box.rows:
        now = row
    print(k, now.area())


def main() -> None:
    for n in range(4):
        box = Box(n)
        for k in range(9):
            several(box, k)
            solid(box, k)


if __name__ == "__main__":
    main()
