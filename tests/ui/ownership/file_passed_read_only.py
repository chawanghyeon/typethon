import sys
from typing import BinaryIO, TextIO

from typethon import own


def show(out: TextIO, rows: list[str]) -> None:
    for row in rows:
        out.write(row + "\n")


def size(src: BinaryIO) -> int:
    total = 0
    for line in src:
        total += len(line)
    return total


class Log:
    def __init__(self, out: own[TextIO]) -> None:
        self.out: TextIO = out


def main() -> None:
    show(sys.stdout, ["a", "b"])
    with open("/etc/hosts", "rb") as f:
        print(size(f) > 0)
    g = open("/etc/hosts")
    log = Log(g)
    print(g.readline())
    log.out.close()


if __name__ == "__main__":
    main()
