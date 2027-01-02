import codecs
import io
import os
import tempfile

NAMES = ("utf-8", " u8 ", "utf-8-sig", "ISO 8859-1", "iso8859.1", "utf.8", "ascii", "646", "windows-1252", "utf-16", "UTF-32BE", "", "none")
TEXT = "a\r\né€\U0001f600\nz\r"


def told(data: bytes, name: str, how: str) -> str:
    try:
        return ascii(data.decode(name, how))
    except UnicodeDecodeError as e:
        return f"{e.encoding} {e.start} {e.end} {e}"


def sent(text: str, name: str, how: str) -> str:
    try:
        return repr(text.encode(name, how))
    except UnicodeEncodeError as e:
        return f"{e.encoding} {e.start} {e.end} {e}"


def files(path: str, name: str) -> None:
    with open(path, "w", encoding=name, errors="replace", newline="") as f:
        f.write(TEXT)
        f.write("more\n")
    with open(path, "a", encoding=name) as f:
        f.write("end\n")
    with open(path, "rb") as g:
        print(name, g.read())
    with open(path, encoding=name) as f:
        print(ascii(f.read(3)), ascii(f.readline()), [ascii(line) for line in f])
        f.seek(0)
        print(ascii(f.readline()))
        at = f.tell()
        rest = f.read()
        f.seek(at)
        print(f.read() == rest, ascii(rest))


def main() -> None:
    for name in NAMES:
        try:
            print(repr(name), codecs.lookup(name).name)
        except LookupError as e:
            print(repr(name), e)
    wide = TEXT.encode("utf-16")
    for how in ("strict", "ignore", "replace", "backslashreplace"):
        for name in ("utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le", "utf-8-sig", "cp1252", "latin-1"):
            for data in (wide, b"\x3d\xd8", b"\x3d\xd8a\0", b"\0\xdcb\0", b"abc", b"\x81\x8d", b"\xef\xbb\xbfa\xff", b"\xff\xfea", b""):
                print(name, how, told(data, name, how))
    for how in ("strict", "ignore", "replace", "backslashreplace", "xmlcharrefreplace"):
        for name in ("utf-16", "utf-32-be", "utf-8-sig", "cp1252", "latin-1", "ascii"):
            print(name, how, sent("a€é\u0142\U0001f600b", name, how))
    for name in ("utf-8", "utf-16", "utf-8-sig", "utf-32"):
        decoder = codecs.getincrementaldecoder(name)()
        encoder = codecs.getincrementalencoder(name)()
        print(encoder.encode("é"), encoder.encode("b"))
        data = TEXT.encode(name)
        print(ascii([decoder.decode(data[at : at + 1]) for at in range(len(data))]), ascii(decoder.decode(b"", True)))
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "text.txt")
        for name in ("utf-8-sig", "utf-16", "utf-16-be", "utf-32", "cp1252", "latin-1"):
            files(path, name)
    held = io.BytesIO("\ufeffa,b\n1,é\n".encode())
    print([line for line in io.TextIOWrapper(held, encoding="utf-8-sig")])


if __name__ == "__main__":
    main()
