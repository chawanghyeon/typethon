from __future__ import annotations

from collections.abc import Iterator
from typing import Self

from typethon import inout, own

LITTLE: int = 1
BOM_UTF8 = b"\xef\xbb\xbf"
BOM_UTF16_LE = b"\xff\xfe"
BOM_UTF16_BE = b"\xfe\xff"
BOM_UTF32_LE = b"\xff\xfe\x00\x00"
BOM_UTF32_BE = b"\x00\x00\xfe\xff"
BOM_UTF16 = BOM_UTF16_LE * LITTLE + BOM_UTF16_BE * (1 - LITTLE)
BOM_UTF32 = BOM_UTF32_LE * LITTLE + BOM_UTF32_BE * (1 - LITTLE)
BOM_LE = BOM_UTF16_LE
BOM_BE = BOM_UTF16_BE
BOM = BOM_UTF16
BOM32_LE = BOM_UTF16_LE
BOM32_BE = BOM_UTF16_BE
BOM64_LE = BOM_UTF32_LE
BOM64_BE = BOM_UTF32_BE


class CodecInfo:
    def __init__(self, name: str) -> None:
        self.name: str = name


def normalized(encoding: str) -> str:
    kept: list[str] = []
    apart = False
    for c in encoding:
        if c.isascii() and (c.isalnum() or c == "."):
            if apart and len(kept) > 0:
                kept.append("_")
            kept.append(c.lower())
            apart = False
        else:
            apart = True
    return "".join(kept)


def lookup(encoding: str, table: str) -> CodecInfo:
    if "\0" in encoding:
        raise ValueError("embedded null character")
    key = normalized(encoding)
    rows = table
    if "." in key:
        key = key.replace(".", "_")
        rows = table[: table.find("\n\n") + 1]
    at = rows.find(f"\n{key} ")
    if at < 0:
        raise LookupError(f"unknown encoding: {encoding}")
    start = at + len(key) + 2
    return CodecInfo(rows[start : rows.find("\n", start)])


def is_open_prefix(tail: bytes) -> bool:
    first = tail[0]
    size = 2 if first < 0xE0 else 3 if first < 0xF0 else 4
    if first < 0xC2 or first > 0xF4 or len(tail) >= size:
        return False
    if len(tail) == 1:
        return True
    low = 0xA0 if first == 0xE0 else 0x90 if first == 0xF0 else 0x80
    high = 0x8F if first == 0xF4 else 0xBF
    return low <= tail[1] and tail[1] <= high


def whole_length(data: bytes, codec: str) -> int:
    if codec != "utf-8":
        return len(data)
    at = len(data) - 1
    while at >= 0 and len(data) - at < 4 and data[at] >= 0x80 and data[at] < 0xC0:
        at -= 1
    return at if at >= 0 and is_open_prefix(data[at:]) else len(data)


def ascii_text(data: bytes, errors: str) -> str:
    if errors == "ignore":
        return data.decode("ascii", "ignore")
    if errors == "replace":
        return data.decode("ascii", "replace")
    return data.decode("ascii")


def decoded(data: bytes, codec: str, errors: str) -> str:
    if codec == "ascii":
        return ascii_text(data, errors)
    if codec == "iso8859-1":
        return data.decode("latin-1")
    if errors == "ignore":
        return data.decode("utf-8", "ignore")
    if errors == "replace":
        return data.decode("utf-8", "replace")
    return data.decode("utf-8")


def decoded_part(data: bytes, size: int, codec: str, errors: str) -> str:
    if size == len(data):
        return decoded(data, codec, errors)
    return decoded(data[:size] + b"a", codec, errors)[:-1]


def ascii_data(text: str, errors: str) -> bytes:
    if errors == "ignore":
        return text.encode("ascii", "ignore")
    if errors == "replace":
        return text.encode("ascii", "replace")
    return text.encode("ascii")


def encoded(text: str, codec: str, errors: str) -> bytes:
    if codec == "ascii":
        return ascii_data(text, errors)
    if codec == "utf-8":
        return text.encode("utf-8")
    if errors == "ignore":
        return text.encode("latin-1", "ignore")
    if errors == "replace":
        return text.encode("latin-1", "replace")
    return text.encode("latin-1")


class IncrementalDecoder:
    def __init__(self, errors: str = "strict") -> None:
        self.errors: str = errors
        self.buffer: bytes = b""

    def decode(self: inout[Self], input: bytes, final: bool = False) -> str:
        data = self.buffer + input
        size = len(data) if final else whole_length(data, "utf-8")
        text = decoded_part(data, size, "utf-8", self.errors)
        self.buffer = data[size:]
        return text

    def reset(self: inout[Self]) -> None:
        self.buffer = b""

    def getstate(self) -> tuple[bytes, int]:
        return self.buffer, 0

    def setstate(self: inout[Self], state: tuple[bytes, int]) -> None:
        self.buffer = state[0]


class StreamReaderWriter:
    def __init__(
        self, *, ttw__stream: own[ttw__byte_file], ttw__encoding: str, ttw__codec: str, ttw__errors: str
    ) -> None:
        self.stream: ttw__byte_file = ttw__stream
        self.encoding: str = ttw__encoding
        self.ttw__codec: str = ttw__codec
        self.errors: str = ttw__errors
        self.ttw__kept: bytes = b""
        self.ttw__text: str = ""
        self.ttw__at: int = 0
        self.ttw__lines: list[str] = []
        self.ttw__line: int = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.stream.close()

    def close(self: inout[Self]) -> None:
        self.stream.close()

    def flush(self: inout[Self]) -> None:
        self.stream.flush()

    def reset(self: inout[Self]) -> None:
        self.ttw__kept = b""
        self.ttw__text = ""
        self.ttw__at = 0
        self.ttw__lines = []
        self.ttw__line = 0

    def seek(self: inout[Self], offset: int) -> None:
        self.stream.seek(offset)
        self.reset()

    def ttw__load(self: inout[Self]) -> None:
        ahead = self.ttw__text[self.ttw__at :] + "".join(self.ttw__lines[self.ttw__line :])
        data = self.ttw__kept + self.stream.read()
        size = whole_length(data, self.ttw__codec)
        text = decoded_part(data, size, self.ttw__codec, self.errors)
        self.reset()
        self.ttw__kept = data[size:]
        self.ttw__text = ahead + text

    def read(self: inout[Self], size: int = -1) -> str:
        if size < 0 or self.ttw__line < len(self.ttw__lines) or self.ttw__at + size > len(self.ttw__text):
            self.ttw__load()
        end = len(self.ttw__text) if size < 0 else min(len(self.ttw__text), self.ttw__at + size)
        out = self.ttw__text[self.ttw__at : end]
        self.ttw__at = end
        return out

    def readline(self: inout[Self]) -> str:
        if self.ttw__line == len(self.ttw__lines):
            self.ttw__load()
            self.ttw__lines = self.ttw__text.splitlines(keepends=True)
            self.ttw__text = ""
        if self.ttw__line == len(self.ttw__lines):
            return ""
        self.ttw__line += 1
        return self.ttw__lines[self.ttw__line - 1]

    def readlines(self: inout[Self]) -> list[str]:
        return self.read().splitlines(keepends=True)

    def __iter__(self: inout[Self]) -> Iterator[str]:
        while True:
            line = self.readline()
            if line == "":
                return
            yield line

    def write(self: inout[Self], data: str) -> None:
        self.stream.write(encoded(data, self.ttw__codec, self.errors))

    def writelines(self: inout[Self], lines: list[str]) -> None:
        self.write("".join(lines))


__all__ = [
    "BOM",
    "BOM32_BE",
    "BOM32_LE",
    "BOM64_BE",
    "BOM64_LE",
    "BOM_BE",
    "BOM_LE",
    "BOM_UTF8",
    "BOM_UTF16",
    "BOM_UTF16_BE",
    "BOM_UTF16_LE",
    "BOM_UTF32",
    "BOM_UTF32_BE",
    "BOM_UTF32_LE",
    "CodecInfo",
    "IncrementalDecoder",
    "StreamReaderWriter",
]
