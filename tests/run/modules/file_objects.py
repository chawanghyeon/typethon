import io
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import IO, BinaryIO, Self, TextIO

from typethon import inout, own


def dump(out: inout[TextIO], n: int) -> None:
    for i in range(n):
        print("row", i, file=out)
    out.writelines(["x\n", "y\n"])


def count(src: inout[TextIO]) -> int:
    n = 0
    for line in src:
        n += len(line)
    return n


def head(src: inout[IO[str]]) -> list[str]:
    return [src.readline().strip(), src.read(3), src.read()]


def raw(src: inout[BinaryIO]) -> int:
    return sum(len(line) for line in src)


class Printer:
    def __init__(self, out: own[TextIO]) -> None:
        self.out: TextIO = out

    def show(self: inout[Self], s: str) -> None:
        self.out.write(s + "\n")
        self.out.flush()

    def lines(self: inout[Self]) -> Iterator[str]:
        for line in self.out:
            yield line.upper()


def opened(path: str) -> TextIO:
    return open(path) if path != "-" else sys.stdout


def main() -> None:
    b = io.StringIO()
    dump(b, 2)
    print(b.getvalue())
    dump(sys.stdout, 1)
    dump(sys.stdout, 2)
    path = tempfile.mkdtemp() + "/lines.txt"
    with open(path, "w") as f:
        dump(f, 3)
        print(f.closed, f.writable(), f.isatty())
    print(f.closed)
    with open(path) as f:
        print(count(f))
    with opened(path) as g:
        print(head(g))
    with open(path, "rb") as h:
        print(raw(h))
    print(raw(io.BytesIO(b"a\nbc\n")))
    Printer(sys.stdout).show("hello")
    p = Printer(open(path))
    print(list(p.lines()))
    with open(path) as f:
        print([line.strip() for line in f])
    for i, line in enumerate(open(path)):
        print(i, line, end="")
    out = sys.stdout
    out.write("out\n")
    print(sum(len(x) for x in open(path)), list(open(path))[:1])
    with Path(path).open() as q:
        print(count(q))


if __name__ == "__main__":
    main()
