import os
import tempfile


def places(path: str, name: str) -> None:
    with open(path, "w", encoding=name) as f:
        f.write("café\nnaïve\nend\n")
    with open(path, encoding=name) as f:
        first = f.readline()
        here = f.tell()
        print(name, repr(first), here, repr(f.read(2)), f.tell(), repr(f.read()), f.tell() == os.path.getsize(path))
        print(f.seek(here), repr(f.readline()), f.tell(), repr(f.read(1)), f.tell(), f.seek(0), repr(f.readline()))


def kept(path: str) -> None:
    with open(path, "wb") as raw:
        raw.write(b"\xe9a\r\nb\r\n")
    with open(path, encoding="latin-1", newline="\n") as f:
        print(repr(f.readline()), f.tell(), repr(f.readline()), f.tell())


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "text")
        places(path, "utf-8")
        places(path, "utf-8-sig")
        places(path, "latin-1")
        places(path, "cp1252")
        places(path, "utf-16-le")
        places(path, "utf-16-be")
        kept(path)


if __name__ == "__main__":
    main()
