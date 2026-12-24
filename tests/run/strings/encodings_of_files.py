import csv
import tempfile
from pathlib import Path


def show(raw: bytes, name: str) -> None:
    try:
        print(name, repr(raw.decode(name)))
    except UnicodeDecodeError as e:
        print(name, e)


def wide(raw: bytes) -> None:
    try:
        print(repr(raw.decode("utf-16")))
    except UnicodeDecodeError as e:
        print(e)
    print(repr(raw.decode("utf-16-le", "replace")), repr(raw.decode("utf-16-be", "ignore")))
    print(repr(raw.decode("cp1252", "replace")), repr(raw.decode("utf-8-sig", "replace")))


def main() -> None:
    samples = [
        b"\xff\xfea\x00b",
        b"\xfe\xff\x00a\x00",
        b"\x00\xdca\x00",
        b"\x00\xd8a\x00",
        b"\x00\xd8",
        b"\x00\xd8\x00",
        b"\xef\xbb\xbfa\xc3\xa9",
        b"",
        b"a\x81\x80\x9f",
        b"\xff\xfe=\xd8\x00\xdex\x00",
    ]
    for raw in samples:
        wide(raw)
        for name in ("utf-16", "UTF_16LE", "utf-16-be", "utf-8-sig", "cp1252", "windows-1252"):
            show(raw, name)
    for text in ("a€é", "a😀b", "Āā", ""):
        print(text.encode("utf-16"), text.encode("utf-16-be"), text.encode("utf-8-sig"))
        print(text.encode("cp1252", "replace"), text.encode("cp1252", "xmlcharrefreplace"))
        try:
            print(text.encode("windows-1252"))
        except UnicodeEncodeError as e:
            print(e)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "a.csv"
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["name", "é"])
            writer.writerow(["x", "1"])
        print(path.read_bytes())
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                print(row)
        with open(path, "a", encoding="utf-8-sig") as f:
            print(f.write("tail\n"))
        print(path.read_bytes())
        for name in ("utf-16", "latin-1", "cp1252", "utf-8", "ascii"):
            try:
                with open(path, "w", encoding=name) as f:
                    print(f.write("aé\nb"), f.write("c\r\n"))
                with open(path, "a", encoding=name) as f:
                    f.write("d")
                with open(path, encoding=name) as f:
                    print(name, repr(f.read()), path.read_bytes())
            except UnicodeEncodeError as e:
                print(name, e)
        with open(path, "w", encoding="latin-1", errors="replace") as f:
            f.write("€é")
        with open(path, encoding="latin-1") as f:
            print(repr(f.readline()), repr(f.read()))


if __name__ == "__main__":
    main()
