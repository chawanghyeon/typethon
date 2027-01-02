import gzip
import io
import random
import tempfile
import zlib
from pathlib import Path


def tried(data: bytes) -> str:
    try:
        return repr(gzip.decompress(data))
    except (EOFError, gzip.BadGzipFile, zlib.error) as e:
        return f"{type(e).__name__} {e}"


def read(data: bytes) -> str:
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
            return repr(f.read())
    except (EOFError, gzip.BadGzipFile, zlib.error) as e:
        return f"{type(e).__name__} {e}"


def main() -> None:
    random.seed(1)
    body = b"".join([bytes([random.randrange(97, 110)]) * random.randrange(1, 9) for _ in range(9000)])
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        for level in (9, 6, 1, 0):
            with gzip.GzipFile(root / "a.bin.gz", "wb", level, mtime=5) as f:
                for at in range(0, len(body), 1000):
                    f.write(body[at : at + 1000])
                print(f.tell(), f.writable(), f.readable())
            raw = (root / "a.bin.gz").read_bytes()
            print(gzip.decompress(raw) == body)
        with gzip.open(root / "a.bin.gz", "ab") as f:
            f.write(b"more")
        with gzip.open(root / "a.bin.gz") as f:
            print(f.seek(len(body) - 5), f.read(), f.tell(), f.seek(3), f.read(4), f.seek(0, 2))
            f.seek(0)
            whole = b""
            while True:
                part = f.read(100000)
                if not part:
                    break
                whole += part
            print(len(whole), zlib.crc32(whole))
        with gzip.open(root / "t.gz", "wt", encoding="utf-8", newline="\r\n") as t:
            t.write("첫 줄\n")
            print("둘", 3, file=t)
            t.writelines(["a\n", "b"])
        with gzip.open(root / "t.gz", "rt", encoding="utf-8", newline="") as t:
            print(repr(t.read()), t.name == str(root / "t.gz"))
        with gzip.open(root / "t.gz", "rt") as t:
            for line in t:
                print(line, end="|")
        buffer = io.BytesIO()
        with gzip.GzipFile(filename="given.txt", fileobj=buffer, mode="wb", mtime=0) as f:
            f.write(b"abc")
            f.flush()
            f.write(bytearray(b"def"))
        print(buffer.getvalue(), buffer.closed)
        buffer.seek(0)
        with gzip.open(buffer) as f:
            print(f.read(), f.read(), f.mtime)
        with gzip.open(root / "x.gz", "wb") as f:
            try:
                f.read()
            except OSError as e:
                print(e)
        with gzip.open(root / "x.gz", "rb") as f:
            print(f.read())
            try:
                f.write(b"a")
            except OSError as e:
                print(e)
    small = gzip.compress(b"hello gzip", mtime=0)
    print(small[:9], small[10:], len(gzip.compress(b"", 0, mtime=7)))
    for at in (0, 1, 2, 5, 10, 15, 20, 24, 28):
        print(at, tried(small[:at]), tried(small[:at] + b"\x07" + small[at + 1 :]), read(small[:at]), read(small[:at] + b"\xff" + small[at + 1 :]))
    print(tried(small + bytes(20) + small), tried(small + b"x"), read(small + b"ab"), read(small + small))


if __name__ == "__main__":
    main()
