import struct


class Head:
    def __init__(self, file) -> None:
        self.size: int = struct.unpack("<I", file.read(4))[0]


class Body:
    def __init__(self, file, size: int) -> None:
        file.seek(4)
        self.text: str = file.read(size).decode()


class Reader:
    def __init__(self, at: int) -> None:
        self.at: int = at

    def read(self) -> int:
        return self.at


def count(f) -> int:
    f.seek(0)
    return int.from_bytes(f.read(4), "little")


def lines(f) -> int:
    return len([line for line in f.read(100).split("\n") if line.strip()])


def shown(f) -> int:
    head = Head(f)
    return len(Body(f, head.size).text) + count(f)


def main() -> None:
    print(Reader(2).read())


if __name__ == "__main__":
    main()
