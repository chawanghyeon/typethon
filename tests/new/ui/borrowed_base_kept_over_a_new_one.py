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
        self.square: Square = Square(n + 2)
        self.row: Row = Row(n + 3)


def walked(boxes: list[Box]) -> None:
    last = boxes[0].shapes[0]
    for box in boxes:
        now = box.shapes[1]
        if box.square.n % 2 == 0:
            now = box.square
        elif box.square.n % 3 == 0:
            now = box.row
        print(last.area(), now.area())
        last = now
    print(last.area())


def main() -> None:
    walked([Box(n) for n in range(7)])


if __name__ == "__main__":
    main()
