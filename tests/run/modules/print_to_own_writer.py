import io
import os
import tempfile
from pathlib import Path
from typing import Self, TextIO

from typethon import inout


class Log:
    def __init__(self) -> None:
        self.parts: list[str] = []

    def write(self: inout[Self], s: str) -> int:
        self.parts.append(s)
        return len(s)

    def flush(self: inout[Self]) -> None:
        self.parts.append("(flushed)")


class Prefixed:
    def __init__(self) -> None:
        self.text: str = ""
        self.inner: Log = Log()

    def write(self: inout[Self], s: str) -> int:
        self.text += "> " + s
        print(s, len(s), file=self.inner)
        return len(s)


def numbered(log: inout[Log], n: int) -> int:
    log.write(f"<{n}>")
    return n


def opened(path: Path) -> TextIO:
    print("opened")
    return open(path, "w")


def files(folder: str) -> None:
    kept = Path(os.path.join(folder, "kept.txt"))
    print("kept", 2, file=open(kept, "w"))
    print(repr(kept.read_text()))
    print("given", 3, file=opened(kept))
    print(repr(kept.read_text()))


def chosen(first: bool) -> None:
    log, other = Log(), Log()
    print("either", 1, file=log if first else other)
    print(log.parts, other.parts)
    logs = [Log(), Log()]
    print("item", 2, file=logs[1])
    print(logs[0].parts, logs[1].parts)


def main() -> None:
    log = Log()
    print("a", 1, 2.5, None, file=log)
    print(file=log)
    print("x", "y", sep="", end="", file=log, flush=True)
    print(len(log.parts), log.parts[0], sep="-", file=log)
    print(numbered(log, 1), numbered(log, 2), file=log)
    print(log.parts)
    out = Prefixed()
    print("total", [3, 4], file=out)
    print(repr(out.text), out.inner.parts)
    buf = io.StringIO()
    print("kept", 1, None, sep=", ", file=buf)
    print(repr(buf.getvalue()))
    chosen(True)
    chosen(False)
    with tempfile.TemporaryDirectory() as folder:
        files(folder)


if __name__ == "__main__":
    main()
