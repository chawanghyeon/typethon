import gzip
import io
import sys
import tempfile
from pathlib import Path
from typing import TextIO

LINES = "first caf\u00e9\nsecond\n\n\ud55c\uae00 last"


def opened(path: Path) -> TextIO:
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return open(path, encoding="utf-8")


def whole(content: bytes) -> str:
    payload = content
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(content)) as handle:
            payload = handle.read()
    except (OSError, EOFError) as e:
        print(type(e).__name__, e)
    return payload.decode("utf-8", errors="replace")


def read_text(root: Path) -> None:
    packed, plain = root / "a.txt.gz", root / "a.txt"
    packed.write_bytes(gzip.compress(LINES.encode(), mtime=0))
    plain.write_text(LINES, encoding="utf-8")
    for path in (packed, plain):
        with opened(path) as f:
            print(f.readline().rstrip(), [line.rstrip() for line in f])
        print(f.closed)
    with gzip.open(packed, "rt") as g:
        print(repr(g.read(9)), repr(g.read(2)), repr(g.readline(3)), repr(g.readline(sys.maxsize)), repr(g.read()))
        print(g.seek(0), g.readlines(), g.readable(), g.writable())


def read_lines(root: Path) -> None:
    path = root / "ends.gz"
    path.write_bytes(gzip.compress(b"a\r\nb\rc\n", mtime=0) + gzip.compress(b"d", mtime=0))
    with gzip.open(path, "rt") as f:
        print(f.readlines())
    with gzip.open(path, "rt", newline="\n") as f:
        print(f.readlines())
    with gzip.open(path) as g:
        print(g.name == str(path), g.read(3), g.tell(), g.readline(), [line for line in g])
        print(g.seek(2), g.read(2), g.seek(-1, 2), g.read(), g.seek(50), g.read())


def damaged(root: Path) -> None:
    packed = gzip.compress(b"typethon " * 9, mtime=0)
    print(whole(packed) == "typethon " * 9, repr(whole(b"")))
    print(whole(b"plain text"))
    print(len(whole(packed[:-3])) > 0)
    print(len(whole(packed[:-8] + b"\x01\x00\x00\x00" + packed[-4:])) > 0)
    try:
        gzip.open(root / "none.gz", "rt")
    except FileNotFoundError:
        print("no file")
    f = gzip.GzipFile(root / "a.txt.gz")
    f.close()
    try:
        f.read()
    except ValueError as e:
        print(e)


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        read_text(root)
        read_lines(root)
        damaged(root)


if __name__ == "__main__":
    main()
