import io
import sys
from typing import Self, TextIO

from typethon import inout, own


def report(text: str, out: inout[TextIO] = sys.stdout) -> None:
    out.write(f"{text}\n")


class Log:
    def __init__(self, name: str, out: own[TextIO] = sys.stdout) -> None:
        self.name: str = name
        self.out: TextIO = out

    def add(self: inout[Self], text: str) -> None:
        self.out.write(f"{self.name}: {text}\n")


def main() -> None:
    report("one")
    kept = io.StringIO()
    report("two", kept)
    print(repr(kept.getvalue()))
    first, second = Log("a"), Log("b")
    first.add("x")
    second.add("y")
    print("end")


if __name__ == "__main__":
    main()
