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


if __name__ == "__main__":
    main()
