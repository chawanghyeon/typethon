import gzip
import zlib


def read(data: bytes) -> str:
    try:
        return f"{len(gzip.decompress(data))} bytes"
    except zlib.error as e:
        return f"zlib.error {e}"
    except gzip.BadGzipFile as e:
        return f"BadGzipFile {e}"
    except EOFError:
        return "EOFError"


def main() -> None:
    packed = gzip.compress(b"typethon " * 50, 9, mtime=0)
    print(read(packed), read(packed[:-1]))
    print(read(packed[:10] + b"\xff\xff\xff" + packed[13:]))
    print(read(packed[:-8] + b"\x00\x00\x00\x00" + packed[-4:]))
    print(read(packed[:-4] + b"\x01\x00\x00\x00"))
    print(read(packed[:2] + b"\x07" + packed[3:]))
    for flags, extra in (
        (2, b"ab"),
        (4, b"\x02\x00ab"),
        (8, b"name\x00"),
        (16, b"note\x00"),
        (234, b"n\x00ab"),
        (8, b""),
    ):
        marked = packed[:3] + bytes([flags]) + packed[4:10] + extra
        print(flags, read(marked + packed[10:]), read(marked), read(marked[:-1]))
    for size in (1, 2, 3, 9, 10, 11, len(packed) - 8, len(packed) - 4):
        print(size, read(packed[:size]), read(packed + packed[:size]))
    print(read(packed + b"\x00\x00"), read(packed + b"\x00\x00" + packed), read(b""), read(packed + b"x"))


if __name__ == "__main__":
    main()
