import tempfile
from pathlib import Path


class Reader:
    def __init__(self, sep: str | None, most: int | None) -> None:
        self.sep: str | None = sep
        self.most: int | None = most

    def fields(self, line: str) -> list[str]:
        return line.split(self.sep)

    def place(self, line: str) -> int:
        return line.find("a", self.most)


def fields(line: str, sep: str | None) -> list[str]:
    return line.split(sep)


def last(line: bytes, sep: bytes | None) -> list[bytes]:
    return line.rsplit(sep, 1)


def trimmed(text: str, chars: str | None) -> tuple[str, str, str]:
    return text.strip(chars), text.lstrip(chars), text.rstrip(chars)


def trimmed_bytes(data: bytes, chars: bytes | None) -> bytes:
    return data.strip(chars)


def comma(wanted: bool) -> str | None:
    return "," if wanted else None


def ranges(text: str, start: int | None, end: int | None) -> tuple[int, int, int, bool, bool]:
    return (
        text.find("a", start, end),
        text.rfind("a", start, end),
        text.count("a", start, end),
        text.startswith("b", start),
        text.endswith(("n", "a"), start, end),
    )


def without(data: bytes, table: bytes | None, drop: bytes) -> bytes:
    return data.translate(table, drop)


def read_back(path: Path, encoding: str | None, most: int | None) -> tuple[str, str, bytes, bytes]:
    with open(path, encoding=encoding) as f:
        first, rest = f.read(2), f.read(most)
    with open(path, "rb") as raw:
        return first, rest, raw.readline(most), raw.read(None)


def main() -> None:
    line = " a, b  c,d "
    seps: list[str | None] = [None, ",", "  "]
    marks: list[bytes | None] = [None, b" ", b","]
    trims: list[str | None] = [None, " d", ","]
    spans: list[tuple[int | None, int | None]] = [(None, None), (1, None), (None, 4), (2, 5)]
    for sep in seps:
        print(fields(line, sep), Reader(sep, None).fields(line))
    for mark in marks:
        print(last(b" a, b  c,d ", mark), trimmed_bytes(b" a, b,", mark))
    for chars in trims:
        print(trimmed(line, chars))
    for wanted in (True, False):
        print(line.split("," if wanted else None), line.split(comma(wanted), 1), line.strip(" " if wanted else None))
    print(line.strip(None), line.lstrip(None), line.split(None, 1), line.rsplit(sep=None, maxsplit=1))
    for start, end in spans:
        print(ranges("banana", start, end), Reader(None, start).place("banana"))
    print("banana".index("a", None), b"banana".find(b"n", None, 3), "banana".count("a", 2 if line else None, None))
    print(without(b"banana", None, b"n"), without(b"banana", bytes.maketrans(b"a", b"o"), b"n"))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "text"
        path.write_bytes(b"one\ntwo\n")
        print(read_back(path, None, None), read_back(path, "ascii", 3))


if __name__ == "__main__":
    main()
