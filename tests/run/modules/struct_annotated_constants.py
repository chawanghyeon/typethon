import struct
from typing import Final

HEADER: Final = struct.Struct("<4sHI")
TAIL: struct.Struct = struct.Struct(">h")
POINT: Final = "<dd"
COUNT: str = ">H"
SPAN: Final[str] = "<I"


def main() -> None:
    data = HEADER.pack(b"TEXT", 3, 70000) + TAIL.pack(-2)
    print(HEADER.unpack_from(data), HEADER.size, TAIL.unpack_from(data, HEADER.size), HEADER.format)
    pair = struct.pack(COUNT, 2) + struct.pack(POINT, -0.0, 0.5) + struct.pack(SPAN, 9)
    (count,) = struct.unpack_from(COUNT, pair)
    x, y = struct.unpack_from(POINT, pair, struct.calcsize(COUNT))
    print(count, x, y, struct.calcsize(POINT), pair[-4:], COUNT)
    local: struct.Struct = struct.Struct(COUNT)
    print(local.unpack(pair[:2]))


if __name__ == "__main__":
    main()
