import sys
from sys import stderr
from typing import Self, TextIO

from typethon import inout, own


class Report:
    def __init__(self, out: own[TextIO]) -> None:
        self.out: TextIO = out

    def tell(self: inout[Self], text: str) -> None:
        print(text, file=self.out)


def show(out: inout[TextIO], text: str) -> None:
    out.write(text + "\n")


def main() -> None:
    sys.stdout.write("direct\n")
    print("printed", 1, file=sys.stdout)
    print("hidden", file=sys.stderr)
    print("hidden", file=stderr, flush=True)
    out = sys.stdout
    out.write("held\n")
    print("between")
    show(out, "lent")
    Report(sys.stdout).tell("kept")
    print(sys.stdout.name, sys.stdout.encoding, sys.stdout.mode, sys.stdout.fileno())
    sys.stdout.flush()
    sys.stdout.buffer.write(b"bytes\n")
    sys.stdout.buffer.flush()
    sys.stdout.reconfigure(line_buffering=True)
    print(sys.maxsize, sys.byteorder, sys.platform in ("darwin", "linux"), len(sys.argv))
    print(sys.version_info >= (3, 8), sys.version_info[0], sys.version_info.major, sys.version_info[:1])
    print(sys.version_info < (3,), (3, 8) <= sys.version_info, sys.implementation.name)
    print(sys.float_info.epsilon, sys.float_info.max, sys.getdefaultencoding())
    try:
        input("name? ")
    except EOFError as e:
        print(e)
    print(repr(sys.stdin.read()), sys.stdin.readlines())
    try:
        sys.exit("stopped")
    except SystemExit as e:
        print(e.code)
    sys.exit()


if __name__ == "__main__":
    main()
