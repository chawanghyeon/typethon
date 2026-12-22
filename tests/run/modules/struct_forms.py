import struct
from struct import Struct, calcsize, iter_unpack, unpack_from

HEADER = Struct("<4sHH")
FORMAT = ">iIbBhH"


def packing() -> None:
    print(struct.pack("<I", 1), struct.pack(">I", 1), struct.pack("!H", 513))
    print(struct.pack("<bBhH", -1, 255, -2, 65535))
    print(struct.pack(">qQ", -2, 7), struct.pack("<q", -9223372036854775807 - 1))
    print(struct.pack(FORMAT, -5, 5, -1, 1, -300, 300))
    print(struct.pack("<?c3s", True, b"x", b"abcdef"), struct.pack("<4s", b"ab"))
    print(struct.pack("<fd", 1.5, -0.1), struct.pack(">f", 3.14159))
    print(struct.pack("<2H3x", 1, 2), struct.pack("<xI", 9))
    print(struct.pack("@hi", 1, 2), struct.pack("@bi", 1, 2), struct.pack("=bi", 1, 2))
    print(struct.pack("<II", 1, 2), struct.pack("<I I", 3, 4))
    print(struct.pack("<2I", 5, 6), struct.pack(""), struct.pack("<0I"))
    print(HEADER.pack(b"RIFF", 1, 2), HEADER.size, HEADER.format)


def unpacking() -> None:
    data = struct.pack("<iHb", -7, 65000, -3)
    print(struct.unpack("<iHb", data))
    a, b, c = struct.unpack("<iHb", data)
    print(a, b, c)
    print(struct.unpack(">I", b"\x00\x00\x01\x00"), struct.unpack("<I", b"\x00\x00\x01\x00"))
    print(struct.unpack("<q", struct.pack("<q", -123456789012)), struct.unpack(">Q", b"\x00" * 7 + b"\x05"))
    print(struct.unpack("<fd", struct.pack("<fd", 0.5, 2.25)))
    print(struct.unpack("<f", struct.pack("<f", 0.1)))
    print(struct.unpack("<?3sc", b"\x01abcZ"))
    print(struct.unpack("<2B", b"\xff\x01"), struct.unpack("<2b", b"\xff\x01"))
    print(struct.unpack("<x2H", b"\x00\x01\x00\x02\x00"))
    print(HEADER.unpack(b"RIFF\x01\x00\x02\x00"))
    one = struct.unpack("<B", b"\x09")
    print(one, len(one))


def offsets() -> None:
    data = b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00"
    print(unpack_from("<I", data), unpack_from("<I", data, 4), unpack_from("<I", data, offset=8))
    print(struct.unpack_from("<I", data, -4), HEADER.unpack_from(b"junkABCD\x01\x00\x02\x00", 4))
    for pair in iter_unpack("<HH", data):
        print(pair)
    total = 0
    for item in struct.iter_unpack("<I", data):
        total += item[0]
    print(total, calcsize("<I"), struct.calcsize("@hi"), struct.calcsize("<hi"), calcsize("<0I"))


def pack_errors() -> None:
    try:
        struct.pack("<B", 256)
    except struct.error as e:
        print(e)
    try:
        struct.pack("<b", -129)
    except struct.error as e:
        print(e)
    try:
        struct.pack(">H", -1)
    except struct.error as e:
        print(e)
    try:
        struct.pack("<I", 2**32)
    except struct.error as e:
        print(e)
    try:
        struct.pack("<Q", -1)
    except struct.error as e:
        print(e)
    try:
        struct.pack("<c", b"ab")
    except struct.error as e:
        print(e)


def unpack_errors() -> None:
    try:
        struct.unpack("<I", b"\x00\x00")
    except struct.error as e:
        print(e)
    try:
        struct.unpack("<I", b"\x00" * 5)
    except struct.error as e:
        print(e)
    try:
        unpack_from("<I", b"\x00\x00\x00\x00\x01", 3)
    except struct.error as e:
        print(e)
    try:
        unpack_from("<I", b"\x00\x00", -5)
    except struct.error as e:
        print(e)
    try:
        print(list(iter_unpack("<I", b"\x00" * 6)))
    except struct.error as e:
        print(e)
    try:
        struct.pack("<f", 1e300)
    except OverflowError as e:
        print(e)


def main() -> None:
    packing()
    unpacking()
    offsets()
    pack_errors()
    unpack_errors()


if __name__ == "__main__":
    main()
