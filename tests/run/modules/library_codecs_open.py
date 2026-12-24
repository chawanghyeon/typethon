import codecs
import os
import tempfile

LINES = "one\r\ntwo\rthree\x0bfour\u2028five\x85six\n\nlast"


def write(path: str, text: str) -> None:
    with codecs.open(path, "w", "utf-8") as f:  # type: ignore
        f.write(text)
        f.writelines(["", "!"])


def raw(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def show_reads(path: str) -> None:
    with codecs.open(path, "r", encoding="utf-8") as f:  # type: ignore
        print(ascii(f.read()), ascii(f.read()))
    with codecs.open(path, encoding="UTF8") as f:  # type: ignore
        lines = [ascii(line) for line in f]
        print(lines, f.encoding)
    with codecs.open(path, "rb", "utf-8") as f:  # type: ignore
        first, second = f.readline(), f.readline()
        print(ascii(first), ascii(second), ascii(f.read(3)), ascii(f.read(0)), ascii(f.readline()))
        print([ascii(line) for line in f.readlines()], ascii(f.readline()))
        f.seek(0)
        print(ascii(f.read(5)), ascii(f.readline()), ascii(f.read()))


def show_other_codecs(path: str) -> None:
    with codecs.open(path, "w", "latin-1", errors="replace") as f:  # type: ignore
        f.write("caf\xe9 \u20ac\n")
    print(raw(path))
    with codecs.open(path, "a", "ascii", "ignore") as f:  # type: ignore
        f.write("\xe9end\n")
    print(raw(path))
    with codecs.open(path, "r", "iso-8859-1") as f:  # type: ignore
        print(ascii(f.read()))
    with codecs.open(path, "r", "ascii", "replace") as f:  # type: ignore
        print(ascii(f.read()))


def show_errors(path: str) -> None:
    with open(path, "wb") as f:
        f.write(b"ok \xff\n")
    try:
        with codecs.open(path, "r", "utf-8") as g:  # type: ignore
            g.read()
    except UnicodeDecodeError as e:
        print(e)
    try:
        with codecs.open(path, "w", "ascii") as h:  # type: ignore
            h.write("\xe9")
    except UnicodeEncodeError as e:
        print(e)
    with open(path, "wb") as f:
        f.write(b"cut \xe2\x82")
    with codecs.open(path, "r", "utf-8") as g:  # type: ignore
        print(ascii(g.read()))
    try:
        with codecs.open(path + ".missing", "r", "utf-8") as g:  # type: ignore
            print(g.read())
    except FileNotFoundError as e:
        print(e.errno, e.strerror)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "text.txt")
        write(path, LINES)
        print(raw(path))
        show_reads(path)
        show_other_codecs(path)
        show_errors(path)


if __name__ == "__main__":
    main()
