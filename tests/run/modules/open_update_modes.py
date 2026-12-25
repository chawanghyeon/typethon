import io
import json
import sys
import tempfile
from pathlib import Path
from typing import TextIO

from typethon import inout


def lines_in_place(path: Path) -> None:
    path.write_text("alpha\nbeta\n")
    with open(path, "r+", encoding="utf-8") as f:
        print(repr(f.readline()), f.tell())
        print(f.write("gamma\n"), f.tell(), repr(f.read()))
        f.seek(0)
        f.write("ALPHA")
        print(f.tell(), repr(f.read()))
        print(f.readable(), f.writable(), f.seekable())
    print(repr(path.read_text()))


def record_in_place(path: Path) -> None:
    path.write_text('{"runs": 9, "note": "a long note"}')
    with path.open("r+") as f:
        data: dict[str, int | str] = json.load(f)
        data["runs"] = 10
        del data["note"]
        f.seek(0)
        json.dump(data, f)
        print(f.truncate())
    print(path.read_text())


def appended(path: Path) -> None:
    path.write_text("one\n")
    with open(path, "a+") as f:
        print(f.tell(), repr(f.read()))
        f.write("two\n")
        f.seek(0)
        print(f.readlines())
        f.seek(0)
        print(repr(f.readline()))
        f.write("three\n")
        print(f.tell(), repr(f.read()))
    print(repr(path.read_text()))


def created(path: Path) -> None:
    with open(path, "w+") as f:
        f.writelines(f"{n}é\n" for n in range(3000))
        f.seek(0)
        total = 0
        for line in f:
            total += len(line)
        print(total, f.tell())
    with open(path, "w+", encoding="utf-16") as f:
        f.write("a\n")
        f.write("b\n")
        f.seek(0)
        print(repr(f.read()))
    print(path.read_bytes()[2:].decode("utf-16-le"))
    try:
        with open(path, "x+") as f:
            f.write("never")
    except FileExistsError:
        print("exists")


def binary(path: Path) -> None:
    path.write_bytes(b"0123456789")
    with open(path, "rb+") as f:
        print(f.read(3), f.write(b"XY"), f.tell(), f.read(2), f.tell())
        print(f.seek(-2, 2), f.write(b"!"), f.read())
        f.seek(4)
        print(f.truncate(), f.tell(), f.truncate(2), f.tell())
        f.write(b"end")
    print(path.read_bytes())
    with open(path, "b+a") as f:
        f.write(b"+")
        print(f.seek(0), f.read(1), f.write(b"?"), f.seek(0, 2))
    print(path.read_bytes())
    with open(path, "w+b") as f:
        f.write(b"line\nrest")
        f.seek(0)
        print(f.readline(), f.tell(), f.read())


def newlines(path: Path, raw: bool) -> None:
    path.write_bytes(b"a\r\nb\n")
    with open(path, newline="" if raw else None) as f:
        print(repr(f.read()))
    with open(path, "a+", newline=None) as f:
        f.seek(0)
        print(f.readlines())
    with open(path, "w", newline="" if raw else "\n") as f:
        f.write("c\r\n")
    print(path.read_bytes())


def shown(f: inout[TextIO]) -> None:
    print(Path(f.name).name, f.write("shown\n"), f.closed)


def names(path: Path) -> None:
    with open(path, "w+") as f:
        shown(f)
        f.seek(0)
        print(repr(f.read()))
        f.close()
        print(f.closed, Path(f.name).name)
    print(sys.stdout.name)
    buffer = io.StringIO()
    try:
        print(buffer.name)
    except AttributeError as e:
        print(e)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "data.txt"
        lines_in_place(path)
        record_in_place(path)
        appended(path)
        created(path)
        binary(path)
        newlines(path, True)
        newlines(path, False)
        names(path)


if __name__ == "__main__":
    main()
