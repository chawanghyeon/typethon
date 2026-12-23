import os

PATH = f"/tmp/typethon_files_positions_{os.getpid()}.txt"


def store(data: bytes) -> None:
    with open(PATH, "wb") as f:
        f.write(data)


def binary() -> None:
    store(b"first\nsecond\nthird\n")
    with open(PATH, "rb") as f:
        print(f.tell(), f.seek(6), f.tell(), f.readline(), f.tell())
        print(f.seek(-6, 2), f.read(3), f.seek(1, os.SEEK_CUR), f.read(), f.tell())
        print(f.seek(100), f.read(), f.tell(), f.seek(0), f.read(5), f.seek(-2, 1), f.read(2))
        for line in f:
            print(line, f.tell())
        with open(PATH, "ab") as more:
            print(more.tell(), more.write(b"fourth\n"), more.tell(), more.seek(0, 2))
        print(f.read(), f.seek(0), len(f.read()))
        try:
            f.seek(-1)
        except OSError as e:
            print(e)
        try:
            f.seek(0, 5)
        except ValueError as e:
            print(e)
    try:
        f.seek(0)
    except ValueError as e:
        print(e)


def text() -> None:
    store("가나\nabc\nlast".encode())
    with open(PATH) as f:
        print(f.tell(), repr(f.readline()), f.tell(), repr(f.readline()))
        here = f.tell()
        print(f.read(), f.tell(), f.seek(here), f.read())
        print(f.seek(3), repr(f.readline()), f.seek(0), repr(f.readline()), f.seek(0, 1), f.seek(0, 2), repr(f.read()))
        f.seek(0)
        for line in f:
            try:
                print(line.strip(), f.tell())
            except OSError as e:
                print(line.strip(), e)
        print(f.tell())
        for offset, whence in [(1, 1), (1, 2), (-1, 0), (0, 7)]:
            try:
                f.seek(offset, whence)
            except (OSError, ValueError) as e:
                print(e)
        f.seek(1)
        try:
            f.read()
        except UnicodeDecodeError as e:
            print(e)
    store(b"a\r\nb\rc")
    with open(PATH) as f:
        print(repr(f.read()), f.seek(0), repr(f.readline()), f.seek(3), repr(f.read()))


def written() -> None:
    with open(PATH, "w") as f:
        print(f.write("héllo\n"), f.tell(), f.seek(0), f.write("J"), f.tell(), f.seek(0, 2), f.write("end"))
        print(f.tell(), f.seek(9), f.truncate(), f.truncate(8), f.tell())
    with open(PATH, "rb") as raw:
        print(raw.read())
    with open(PATH, "wb") as raw:
        offsets: list[int] = []
        for k in range(4):
            offsets.append(raw.tell())
            raw.write(b"x" * k)
        print(offsets, raw.seek(-2, 2), raw.write(b"yz"), raw.truncate(10), raw.tell())
    with open(PATH, "rb") as raw:
        print(raw.read())
    with open(PATH, "a") as f:
        print(f.tell(), f.write("é"), f.tell())
        try:
            f.truncate(-1)
        except OSError as e:
            print(e)


def main() -> None:
    binary()
    text()
    written()
    os.remove(PATH)


if __name__ == "__main__":
    main()
