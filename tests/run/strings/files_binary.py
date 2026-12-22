import os
from collections.abc import Iterator

PATH = "/tmp/typethon_files_binary.bin"
MISSING = "/tmp/typethon_no_such_dir/none.bin"


def write_chunks(path: str, chunks: list[bytes]) -> int:
    total = 0
    with open(path, "wb") as f:
        for c in chunks:
            total += f.write(c)
        total += f.write(b"")
    return total


def append_chunk(path: str, chunk: bytes) -> None:
    with open(path, "ab") as f:
        f.write(chunk)


def read_whole(path: str) -> None:
    with open(path, "rb") as f:
        data = f.read()
    print(len(data), data.count(b"\n"), data[:6])
    with open(path, mode="br") as f:
        print(f.read() == data)


def read_pieces(path: str) -> None:
    with open(path, "rb") as f:
        head = f.read(3)
        none = f.read(0)
        more = f.read(4)
        print(head, none, more)
        print(f.readline())
        print(f.read(5))
        print(len(f.read()))
        at_end = f.read(5)
        again = f.read()
        line = f.readline()
        print(at_end, again, line, f.read(-1))


def lines(path: str) -> None:
    with open(path, "rb") as f:
        first = f.readline()
        rest = f.readlines()
    print(first, len(rest), rest[-1])
    with open(path, "rb") as f:
        for line in f:
            print(len(line), line)


def stream(path: str) -> list[bytes]:
    out: list[bytes] = []
    with open(path, "rb") as f:
        for line in f:
            out.append(line.upper())
    return out


def generated(path: str) -> Iterator[bytes]:
    with open(path, "rb") as f:
        yield from f


def raw_bytes(path: str) -> None:
    with open(path, "wb") as f:
        f.write(bytes([0, 255, 13, 10, 13, 128, 10]))
    with open(path, "rb") as f:
        data = f.read()
    print(list(data))
    with open(path, "rb") as f:
        print(f.readlines())


def errors(path: str) -> None:
    try:
        with open(MISSING, "rb") as f:
            print(f.read())
    except FileNotFoundError as e:
        print("not found", e)
    try:
        with open(path, "xb") as f:
            f.write(b"x")
    except FileExistsError as e:
        print("exists", e)
    f = open(path, "rb")
    f.close()
    try:
        f.read(1)
    except ValueError as e:
        print("closed", e)
    with open(path, "wb") as f:
        try:
            f.read()
        except OSError:
            print("not readable")


def main() -> None:
    print(write_chunks(PATH, [b"one\n", b"two\n", "h\u00e9llo\n".encode(), b"\x00\x01\xff\n"]))
    append_chunk(PATH, b"tail without newline")
    read_whole(PATH)
    read_pieces(PATH)
    lines(PATH)
    print(stream(PATH))
    for part in generated(PATH):
        print(part)
    raw_bytes(PATH)
    errors(PATH)
    os.remove(PATH)
    print("done")


if __name__ == "__main__":
    main()
