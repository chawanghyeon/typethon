import struct

HEADER = struct.Struct("<HH")
size = struct.Struct("<I")


class Box:
    def __init__(self, size: int) -> None:
        self.size: int = size


def width(HEADER: Box) -> int:
    return HEADER.size


def area(size: int, height: int) -> int:
    return size * height


def main() -> None:
    print(width(Box(9)), HEADER.size, HEADER.pack(1, 2))
    print(area(3, 4), size.pack(5))
    print([size + 1 for size in range(3)])


if __name__ == "__main__":
    main()
