import csv
import json
import sys
import tempfile
from pathlib import Path
from typing import BinaryIO, Self, TextIO

from typethon import inout, own


class Tee:
    def __init__(self, outs: own[list[TextIO]]) -> None:
        self.outs: list[TextIO] = outs
        self.count: int = 0

    def write(self: inout[Self], text: str) -> None:
        for i in range(len(self.outs)):
            self.outs[i].write(text)
        self.count += 1

    def close(self: inout[Self]) -> None:
        for i in range(len(self.outs)):
            self.outs[i].flush()


def table(out: inout[TextIO], rows: list[list[str]]) -> None:
    writer = csv.writer(out, lineterminator="\n")
    for row in rows:
        writer.writerow(row)


def store(out: inout[TextIO], data: dict[str, int]) -> None:
    json.dump(data, out)
    out.write("\n")


def chunks(src: inout[BinaryIO], size: int) -> list[int]:
    sizes: list[int] = []
    while True:
        part = src.read(size)
        if not part:
            return sizes
        sizes.append(len(part))


def copy_file(src: inout[TextIO], out: inout[TextIO]) -> int:
    n = 0
    while True:
        text = src.read(4)
        if text == "":
            return n
        n += out.write(text)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder) / "data.txt")
        with open(path, "w") as f:
            tee = Tee([sys.stdout, open(path + ".copy", "w")])
            tee.write("one\n")
            tee.write("zwei und ünf\n")
            tee.close()
            table(f, [["a", "b"], ["1", "x,y"]])
            store(f, {"n": 1})
            g = f
            print("last", file=g)
        print(tee.count, f.closed)
        with open(path) as f:
            print(f.readline(1), f.read(4), f.tell())
            print(copy_file(f, sys.stdout))
        with open(path, "rb") as raw:
            print(chunks(raw, 7), raw.readable(), raw.writable())
            raw.seek(0)
            print(raw.readline(2), raw.readlines()[-1])
        files = [open(path), open(path + ".copy")]
        for i in range(len(files)):
            print(files[i].read(12).split("\n"))
        store(sys.stdout, {"k": 2})
        table(sys.stdout, [["p", "q"]])
        try:
            files[0].write("no")
        except OSError as e:
            print(e)


if __name__ == "__main__":
    main()
