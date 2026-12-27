import os
import tempfile


def lines(path: str, encoding: str) -> None:
    with open(path, "w", encoding=encoding) as f:
        f.write("one\ntw")
    with open(path, encoding=encoding) as reader, open(path, "a", encoding=encoding) as writer:
        print(repr(reader.readline()))
        writer.write("ö\nthree\r\nfo")
        writer.flush()
        print(repr(reader.readline()), repr(reader.readline()))
        writer.write("ur")
        writer.flush()
        print(repr(reader.read(3)))
        writer.write("\nfive\nsix")
        writer.flush()
        for line in reader:
            print(repr(line))
        writer.write("\nend")
        writer.flush()
        print(repr(reader.read()), repr(reader.read()))


def binary(path: str) -> None:
    with open(path, "wb") as f:
        f.write(b"abcd")
    with open(path, "rb") as reader, open(path, "ab") as writer:
        print(reader.read(2))
        writer.write(b"efgh")
        writer.flush()
        print(reader.read(4), reader.tell(), reader.read())
        print(reader.seek(1), reader.read(1))
        writer.write(b"ij\nk")
        writer.flush()
        print(reader.readline(), reader.read(), reader.tell())


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "log")
        lines(path, "utf-8")
        lines(path, "latin-1")
        binary(path)


if __name__ == "__main__":
    main()
