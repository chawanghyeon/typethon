import io
import sys
from typing import Self, TextIO

from typethon import inout, own


class Lines:
    def __init__(self, source: own[TextIO]) -> None:
        self.source: TextIO = source
        self.seen: int = 0

    def next(self: inout[Self]) -> str | None:
        line = self.source.readline()
        if not line:
            return None
        self.seen += 1
        return line.rstrip("\n")


def opened(text: str) -> TextIO:
    return io.StringIO(text) if text else sys.stdin


def main() -> None:
    for text in ("a\nb\n", ""):
        lines = Lines(opened(text))
        while (line := lines.next()) is not None:
            print(line)
        print(lines.seen)


if __name__ == "__main__":
    main()
