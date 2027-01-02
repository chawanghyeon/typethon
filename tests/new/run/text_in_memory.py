import io
import json
from typing import IO, BinaryIO, TextIO

from typethon import inout


def report(out: inout[TextIO], words: list[str]) -> None:
    for word in words:
        print(word, len(word), sep="=", file=out)
    out.writelines([f"{word}\n" for word in words])


def longest(source: inout[IO[str]]) -> str:
    return max([line.strip() for line in source], key=len)


def packed(out: inout[BinaryIO]) -> int:
    return out.write(b"ab\n") + out.write(bytearray(b"cd"))


def refused(f: inout[io.StringIO]) -> None:
    f.close()
    try:
        print(f.getvalue())
    except ValueError as error:
        print(error)
    try:
        f.write("x")
    except ValueError as error:
        print(error, f.closed)


def main() -> None:
    out = io.StringIO()
    report(out, ["a", "가나"])
    print(repr(out.getvalue()), out.tell())
    print(longest(io.StringIO("one\nthree\nno")))
    out.seek(0)
    print(repr(out.read(3)), repr(out.readline()), out.readlines())
    out.seek(1)
    out.write("é!")
    out.truncate(6)
    print(repr(out.getvalue()))
    for newline in (None, "", "\n", "\r\n"):
        text = io.StringIO("a\r\nb\rc\n", newline)
        print(repr(newline), repr(text.getvalue()), text.readlines())
    raw = io.BytesIO(b"12345")
    print(packed(raw), raw.getvalue(), raw.read(), raw.seek(-2, 2), raw.read())
    raw.seek(7)
    raw.write(b"!")
    print(raw.getvalue())
    with io.StringIO() as kept:
        json.dump({"a": [1]}, kept)
        kept.seek(0)
        print(json.load(kept))
    try:
        out.fileno()
    except io.UnsupportedOperation as error:
        print(type(error).__name__, error)
    refused(out)


if __name__ == "__main__":
    main()
