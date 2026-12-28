from dataclasses import dataclass


class Cell:
    def __init__(self, value: int | None) -> None:
        self.value: int | None = value

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Cell):
            return NotImplemented
        if self.value is None or other.value is None:
            return False
        return self.value == other.value

    def __repr__(self) -> str:
        return "?" if self.value is None else str(self.value)


class Shape:
    def __init__(self, size: int) -> None:
        self.size: int = size

    def area(self) -> int:
        return self.size

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Shape) and self.size > 0 and self.area() == other.area()


class Square(Shape):
    def area(self) -> int:
        return self.size * self.size


@dataclass
class Line:
    cells: list[Cell]
    first: Cell | None
    width: int


def main() -> None:
    cells = [Cell(1), Cell(None), Cell(3), Cell(None)]
    print(cells[0] == cells[0], cells[1] == cells[1])
    print(cells[0] in cells, cells[1] in cells, Cell(None) in cells)
    print([cells.index(cell) for cell in cells], [cells.count(cell) for cell in cells], cells.index(cells[3], 1))
    print(cells == cells, cells != cells, cells == [Cell(1), Cell(None), Cell(3), Cell(None)])
    line = Line(cells, Cell(None), 4)
    print(line == line, line == Line([], Cell(None), 4))
    pairs = [(1, Cell(None)), (2, Cell(5))]
    print(pairs == pairs, pairs == [(1, Cell(None)), (2, Cell(5))])
    table = {"a": Cell(None), "b": Cell(2)}
    print(table == table, table == {"a": Cell(None), "b": Cell(2)})
    shapes: list[Shape] = [Square(0), Shape(4), Square(2)]
    print([shape in shapes for shape in shapes], [shapes.count(shape) for shape in shapes], shapes == shapes)
    maybe: Cell | None = Cell(None)
    print(maybe == maybe)


if __name__ == "__main__":
    main()
