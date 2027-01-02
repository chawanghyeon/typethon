import random
import zlib


def told(data: bytes, wbits: int) -> str:
    try:
        return repr(zlib.decompress(data, wbits))
    except zlib.error as e:
        return str(e)


def main() -> None:
    random.seed(4)
    texts = [b"", b"a", b"hello hello hello " * 50, bytes([random.randrange(256) for _ in range(3000)]), bytes(40000)]
    for text in texts:
        for level in (-1, 0, 1, 6, 9):
            for wbits in (15, -15, 31, 9):
                packed = zlib.compress(text, level, wbits)
                print(len(packed), zlib.crc32(packed), zlib.adler32(packed), zlib.decompress(packed, wbits) == text)
        made = zlib.compressobj(9, zlib.DEFLATED, -15, 9, zlib.Z_FILTERED)
        parts = [made.compress(text[at : at + 1000]) for at in range(0, len(text), 1000)]
        parts.append(made.flush(zlib.Z_SYNC_FLUSH))
        twin = made.copy()
        parts.append(made.flush())
        print(len(b"".join(parts)), zlib.crc32(b"".join(parts)), twin.flush())
        back = zlib.decompressobj(-15)
        whole = b"".join(parts) + b"tail"
        got = back.decompress(whole, 100)
        other = back.copy()
        rest = b""
        while not back.eof:
            rest += back.decompress(back.unconsumed_tail, 5000)
        print(len(got), len(rest), back.unused_data, back.eof, other.flush() == rest, back.decompress(b"x"), back.unused_data, back.flush())
    whole = zlib.compress(b"hello hello hello")
    for wbits in (-16, -15, -8, -7, 0, 7, 8, 15, 16, 31, 32, 40, 47, 48):
        print(wbits, told(whole, wbits))
    for at in range(0, len(whole), 3):
        print(told(whole[:at], 15), told(whole[:at] + b"\xff" + whole[at + 1 :], 15))
    words = zlib.compressobj(zdict=b"hello world")
    packed = words.compress(b"hello world again") + words.flush()
    print(packed, told(packed, 15))
    print(zlib.decompressobj(zdict=b"hello world").decompress(packed))
    for call in range(7):
        try:
            if call == 0:
                zlib.decompressobj(zdict=b"wrong").decompress(packed)
            elif call == 1:
                zlib.decompressobj().decompress(packed)
            elif call == 2:
                zlib.compressobj(12)
            elif call == 3:
                zlib.compress(b"", 10)
            elif call == 4:
                zlib.decompressobj(60)
            elif call == 5:
                zlib.decompressobj().decompress(b"what")
            else:
                zlib.decompressobj().decompress(b"", -1)
        except (zlib.error, ValueError) as e:
            print(type(e).__name__, e)


if __name__ == "__main__":
    main()
