import struct


class Reference:
    def __init__(self, data):
        self.start, self.size = struct.unpack("<BB", data)


class Header:
    LAYOUT = "<B2s2s"

    first = None
    last = None

    def __init__(self, data: bytes) -> None:
        self.kind, self.first, self.last = struct.unpack(self.LAYOUT, data)
        self.first = Reference(self.first)
        self.last = Reference(self.last)


def main() -> None:
    print(Reference(b"ab").size, Header(b"abcde").first.size)


if __name__ == "__main__":
    main()
