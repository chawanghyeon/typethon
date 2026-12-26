import gzip
import struct
import zlib


def stamped(stamp: int) -> str:
    try:
        return str(gzip.compress(b"x", 9, mtime=stamp)[4:8])
    except struct.error as e:
        return f"{type(e).__name__} {e}"


def leveled(level: int, stamp: int) -> str:
    try:
        made = gzip.compress(b"x" * 100, level, mtime=stamp)
        return f"{len(made)} {gzip.decompress(made) == b'x' * 100}"
    except zlib.error as e:
        return f"{type(e).__name__} {e}"


def windowed(wbits: int) -> str:
    try:
        return str(zlib.decompress(zlib.compress(b"hello hello", 6, wbits), 15 if wbits > 0 else -15))
    except zlib.error as e:
        return f"error {e}"


def main() -> None:
    for stamp in (0, 1, 2**32 - 1, 2**32, 2**32 + 5, -1, 2**62):
        print("mtime", stamp, stamped(stamp))
    for level in (-1, 0, 9, 10, -2):
        print("level", level, leveled(level, 0), leveled(level, 5))
    for wbits in (7, 8, 9, 15, 24, -8, -9):
        print("window", wbits, windowed(wbits))


if __name__ == "__main__":
    main()
