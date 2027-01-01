from dataclasses import dataclass
from typing import BinaryIO, Literal, Self, TextIO

from typethon import inout, own

PATH = "target/xtask/everyday.txt"


class Log:
    def __init__(self) -> None:
        self.parts: list[str] = []

    def write(self: inout[Self], text: str) -> int:
        self.parts.append(text)
        return len(text)

    def flush(self: inout[Self]) -> None:
        self.parts.append("flushed")


@dataclass
class Report:
    out: TextIO
    count: int = 0

    def line(self: inout[Self], text: str) -> None:
        self.count += 1
        print(self.count, text, file=self.out)


def header(f: inout[TextIO], title: str) -> None:
    print("#", title, file=f)
    f.write("-" * len(title) + "\n")


def size_of(f: inout[BinaryIO]) -> int:
    return f.seek(0, 2)


def saved(mode: Literal["a", "w"], text: str) -> None:
    with open(PATH, mode) as f:
        f.write(text)


def either(more: bool) -> None:
    mode = "a" if more else "w"
    with open(PATH, mode, encoding="utf-8") as f:
        f.write(f"{more}\n")


def caught() -> None:
    for n in range(12):
        try:
            if n == 0:
                open("")
            elif n == 1:
                open(-1)
            elif n == 2:
                open(99)
            elif n == 3:
                open("a\0b")
            elif n == 4:
                open("/")
            elif n == 5:
                open("target", "w")
            elif n == 6:
                open(PATH, encoding="zz")
            elif n == 7:
                open(PATH, "x")
            elif n == 8:
                with open(PATH) as f:
                    f.write("x")
            elif n == 9:
                with open(PATH, "a") as f:
                    f.read()
            elif n == 10:
                with open(PATH, "ab") as b:
                    b.read()
            else:
                open("/no/such/file").close()
        except OSError as e:
            print(n, "OSError", e.errno, e.strerror, e.filename, repr(e), e)
        except ValueError as e:
            print(n, "ValueError", repr(e))
        except LookupError as e:
            print(n, "LookupError", repr(e))


def closed() -> None:
    with open(PATH, encoding="utf-8") as f:
        print(f, f.name == PATH, f.mode, f.encoding, f.closed, f.readable(), f.writable(), f.seekable(), f.isatty())
    print(f.closed)
    f.close()
    for n in range(9):
        try:
            match n:
                case 0:
                    f.read()
                case 1:
                    f.tell()
                case 2:
                    f.flush()
                case 3:
                    f.readable()
                case 4:
                    f.fileno()
                case 5:
                    for line in f:
                        print(line)
                case 6:
                    f.write("x")
                case 7:
                    f.seek(0)
                case _:
                    with f:
                        pass
        except ValueError as e:
            print(n, e)


def big() -> None:
    with open(PATH, "w") as f:
        for n in range(20000):
            f.write(f"line {n} é\n")
    total = 0
    with open(PATH) as f:
        for line in f:
            total += len(line)
    with open(PATH) as f:
        text = f.read()
    with open(PATH, "rb") as b:
        data = b.read()
        end = size_of(b)
    print(total, len(text), len(data), end, text[-12:] == "line 19999 é"[-11:] + "\n", data.decode() == text)
    with open(PATH) as f:
        parts: list[str] = []
        while part := f.read(4097):
            parts.append(part)
        print(len(parts), "".join(parts) == text)
    with open(PATH, "rb") as b:
        size = 0
        while chunk := b.read(10007):
            size += len(chunk)
        print(size)


def both() -> None:
    with open(PATH, "w+") as f:
        f.write("abc\ndef\n")
        f.seek(0)
        print(repr(f.readline()), f.tell())
        f.write("X")
        f.seek(0)
        print(repr(f.read()))
        f.seek(2)
        f.truncate()
        f.seek(0)
        print(f.readlines())
    with open(PATH, "r+b") as b:
        print(b.read(1), b.write(b"ZZ"), b.tell(), b.seek(0), b.read())
        buf = bytearray(2)
        b.seek(1)
        print(b.readinto(buf), buf)


def main() -> None:
    log = Log()
    print("a", 1, 2.5, [1], sep="|", end="!", file=log)
    print(*[1, 2], "z", file=log, flush=True)
    print(log.parts)
    saved("w", "first\n")
    saved("a", "second")
    either(True)
    with open(PATH, "a") as f:
        header(f, "title")
        print(file=f)
        print("none", file=None)
    report = Report(open(PATH, "a"))
    report.line("x")
    report.line("y")
    report.out.close()
    with open(PATH) as g:
        print(g.read())
    with open(PATH) as g:
        print(next(g), next(g, "none"), [line.strip() for line in g], next(g, "none"))
    lines = [line.rstrip() for line in open(PATH)]
    print(lines, open(PATH).read().count("\n"), len(list(open(PATH, "rb"))))
    caught()
    closed()
    big()
    both()


if __name__ == "__main__":
    main()
