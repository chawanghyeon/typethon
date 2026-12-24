import os
import tempfile
from tempfile import NamedTemporaryFile, TemporaryFile


def named_bytes(folder: str) -> None:
    with NamedTemporaryFile(suffix=".bin", prefix="part-", dir=folder) as f:
        path = f.name
        name = os.path.basename(path)
        print(name.startswith("part-"), name.endswith(".bin"), len(name), os.path.dirname(path) == folder)
        print(f.write(b"one\ntwo\nthree"), f.tell(), f.readable(), f.writable(), f.seekable(), f.closed)
        f.flush()
        with open(path, "rb") as other:
            print(other.read())
        print(f.read(), f.seek(0), f.read(5), f.tell())
        print(f.readline(), f.readline(2), f.readlines(), f.readline())
        print(f.seek(-5, 2), f.read(), f.seek(1), f.seek(2, 1), f.write(b"!"))
        f.seek(0)
        for line in f:
            print(line)
        print(f.truncate(4), f.seek(0), f.read())
        f.writelines([b"a", b"b"])
        print(f.seek(0), f.read(), os.path.exists(path))
    print(os.path.exists(path))


def named_text(folder: str) -> None:
    with tempfile.NamedTemporaryFile("w+", encoding="utf-8", dir=folder) as f:
        print(f.write("héllo\r\nwörld\rlast 한글\n"), f.tell())
        print(f.seek(0), repr(f.read(6)), repr(f.read(3)), f.tell())
        print(repr(f.readline()), repr(f.readline(4)), repr(f.read()))
        f.seek(0)
        print([line for line in f], f.tell())
        f.seek(0)
        for line in f:
            print(repr(line))
            break
        try:
            print(f.tell())
        except OSError as e:
            print(e)
        print(f.seek(0, 2), f.write("end"), f.seek(0), len(f.readlines()))


def kept(folder: str) -> None:
    f = NamedTemporaryFile("w", suffix=".txt", dir=folder, delete=False)
    path = f.name
    f.write("kept")
    f.close()
    f.close()
    with open(path) as g:
        print(g.read(), f.closed, os.path.exists(path))
    os.unlink(path)
    print(os.listdir(folder))


def dropped(folder: str) -> str:
    f = NamedTemporaryFile(dir=folder)
    f.write(b"gone")
    return f.name


def unnamed() -> None:
    with TemporaryFile() as f:
        for n in range(3000):
            f.write(f"line {n}\n".encode())
        f.seek(0)
        lines = f.readlines()
        print(len(lines), lines[0], lines[-1], f.fileno() > 2)
    with TemporaryFile(mode="w+t", newline="") as g:
        g.write("a\r\nb")
        g.seek(0)
        print([line for line in g])


def errors(folder: str) -> None:
    f = NamedTemporaryFile("w", dir=folder)
    try:
        f.read()
    except OSError as e:
        print(e)
    try:
        f.seek(1, 1)
    except OSError as e:
        print(e)
    try:
        f.seek(0, 7)
    except ValueError as e:
        print(e)
    try:
        f.seek(-3)
    except ValueError as e:
        print(e)
    f.close()
    try:
        f.write("late")
    except ValueError as e:
        print(e)
    g = TemporaryFile("wb")
    try:
        g.read()
    except OSError as e:
        print(e)
    try:
        g.seek(-1)
    except OSError as e:
        print(e)
    g.close()
    try:
        g.write(b"late")
    except ValueError as e:
        print(e)
    try:
        NamedTemporaryFile(dir=os.path.join(folder, "missing"))
    except FileNotFoundError as e:
        print(e.strerror)


def main() -> None:
    with tempfile.TemporaryDirectory() as made:
        folder = os.path.realpath(made)
        named_bytes(folder)
        named_text(folder)
        kept(folder)
        print(os.path.exists(dropped(folder)))
        unnamed()
        errors(folder)


if __name__ == "__main__":
    main()
