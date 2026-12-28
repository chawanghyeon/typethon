class Shape:
    def __init__(self, size: int) -> None:
        self.size: int = size

    def area(self) -> int:
        return 0


class Square(Shape):
    def area(self) -> int:
        return self.size * self.size


class Strip(Shape):
    def area(self) -> int:
        return self.size


def spread(sizes) -> int:
    largest = 0
    for size in sizes:
        largest = max(largest, size)
    return largest * len(sizes)


def total(shapes) -> int:
    found = 0
    for shape in shapes:
        found += shape.area()
    return found


def main() -> None:
    print(spread((3, 4)))
    print(spread((1, 7, 2)))
    print(total([Square(2), Square(3)]))
    print(total([Strip(4), Strip(5)]))


if __name__ == "__main__":
    main()
