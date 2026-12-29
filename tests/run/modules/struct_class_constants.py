import struct
from typing import ClassVar


class Header:
    LAYOUT = "<4sHI"
    TAIL: ClassVar[str] = ">H"
    magic: bytes
    version: int
    size: int
    tail: int

    def __init__(self, data: bytes) -> None:
        self.magic, self.version, self.size = struct.unpack(self.LAYOUT, data[: struct.calcsize(self.LAYOUT)])
        (self.tail,) = struct.unpack_from(Header.TAIL, data, 10)

    @classmethod
    def width(cls) -> int:
        return struct.calcsize(cls.LAYOUT)

    def packed(self) -> bytes:
        return struct.pack(self.LAYOUT, self.magic, self.version, self.size) + struct.pack(self.TAIL, self.tail)


def main() -> None:
    data = b"ONE!\x02\x00\x10\x00\x00\x00\x01\x02"
    header = Header(data)
    print(header.magic, header.version, header.size, header.tail, Header.width())
    print(header.packed() == data, struct.calcsize(Header.LAYOUT))


if __name__ == "__main__":
    main()
