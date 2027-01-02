import random
import struct

HEADER = struct.Struct("<4sHH")


def told(format: str, value: bool | int | float | bytes) -> str:
    try:
        return struct.pack(format, value).hex()
    except struct.error:
        return "error"
    except OverflowError as e:
        return f"OverflowError {e}"


def sized(format: str) -> str:
    try:
        return str(struct.calcsize(format))
    except struct.error as e:
        return str(e)


def main() -> None:
    for code in "bBhHiIlLqQnN":
        for mode in "<@>":
            for value in (0, 5, -1, -129, 256, 200, -32769, 65536, -2147483649, 4294967296, 2**63 - 1):
                print(mode + code, value, told(mode + code, value))
    for bad in ("<", "<5", "<5 I", "z", "<P", "<n", "3", "<e", "<3p", "\0", "<I<", "99999999999999999999s", "bhiq", "bxq0i", "@bP3c d"):
        print(repr(bad), sized(bad))
    print(told("<s", 1), told("<I", 1.5), told("<?", 3), told("<5p", b"abcdefgh"), told("<p", b"abc"), told("<c", b"ab"), told("<f", b"a"))
    for number in (0.0, -0.0, 1.5, 65504.0, 65519.9, 65520.0, 6e-8, 2.9e-8, 3e-8, 1e-46, 1e-45, 1.17549435e-38, 3.4028235e38, 3.4028236e38, float("inf"), float("nan"), 0.1):
        print(number, told("<e", number), told(">f", number), told("<d", number))
    random.seed(3)
    for _ in range(60):
        raw = bytes([random.randrange(256) for _ in range(4)])
        one: tuple[float] = struct.unpack("<f", raw)
        two: tuple[float, float] = struct.unpack(">2e", raw)
        print(one, two, told("<f", one[0]), told("<e", two[0]), told("<f", random.uniform(-1, 1) * 10.0 ** random.randrange(-48, 40)), told("<e", random.uniform(-1, 1) * 10.0 ** random.randrange(-9, 5)))
    data = struct.pack("<iHb?3s", -7, 65000, -3, True, b"abcd")
    a, b, c, d, e = struct.unpack("<iHb?3s", data)
    print(a, b, c, d, e, struct.unpack("<iHb?3s", data))
    row: tuple[int, int, int, bool, bytes] = struct.unpack("<iHb?3s", data)
    print(row[0] + row[1], row)
    buffer = bytearray(8)
    for offset in (1, -5, -2, 5, 0, -8, 9):
        try:
            struct.pack_into("<I", buffer, offset, 1)
        except struct.error as e:
            print(e)
        try:
            print(struct.unpack_from("<I", buffer, offset), buffer)
        except struct.error as e:
            print(e)
    total = 0
    pairs: list[tuple[int, int]] = [(a, b) for a, b in struct.iter_unpack("<HH", bytes(range(16)))]
    for left, right in pairs:
        total += left * right
    print(total, pairs, HEADER.size, HEADER.format, HEADER.unpack(HEADER.pack(b"RIFF", 1, 2)))
    for size in (3, 4):
        try:
            print(list(struct.iter_unpack("<I", bytes(size))), struct.unpack("<I", bytes(size)))
        except struct.error as e:
            print(e)


if __name__ == "__main__":
    main()
