import io
import sys
from contextlib import redirect_stdout
from typing import Self, TextIO

from typethon import inout, own


def report(out: inout[TextIO], word: str) -> None:
    print("report", word, file=out)
    out.write(word + "\n")


class Log:
    def __init__(self, out: own[TextIO] = sys.stdout) -> None:
        self.out: TextIO = out

    def add(self: inout[Self], text: str) -> None:
        self.out.write(f"log: {text}\n")


def main() -> None:
    real = sys.stdout
    report(real, "first")
    buf = io.StringIO()
    with redirect_stdout(buf):
        print("captured")
        report(real, "past the redirect")
        report(sys.stdout, "into the buffer")
    report(real, "last")
    print("buffer:", repr(buf.getvalue()))
    log = Log()
    with redirect_stdout(io.StringIO()) as held:
        log.add("past")
        print("held")
        with redirect_stdout(io.StringIO()):
            log.add("past both")
    print(repr(held.getvalue()))


if __name__ == "__main__":
    main()
