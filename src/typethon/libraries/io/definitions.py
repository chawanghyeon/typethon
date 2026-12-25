from __future__ import annotations

from collections.abc import Iterator
from typing import Self

from typethon import inout, own

UNSUPPORTED = "the file has no such operation"


class TextIO:
    def __init__(self) -> None:
        self.shut: bool = False

    @property
    def name(self) -> str:
        raise AttributeError("'_io.StringIO' object has no attribute 'name'")

    @property
    def closed(self) -> bool:
        return self.shut

    def close(self: inout[Self]) -> None:
        self.shut = True

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def readable(self) -> bool:
        return True

    def writable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def isatty(self) -> bool:
        return False

    def fileno(self) -> int:
        raise OSError("fileno")

    def flush(self: inout[Self]) -> None:
        raise OSError(UNSUPPORTED)

    def tell(self: inout[Self]) -> int:
        raise OSError(UNSUPPORTED)

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        raise OSError(UNSUPPORTED)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        raise OSError(UNSUPPORTED)

    def write(self: inout[Self], s: str) -> int:
        raise OSError(UNSUPPORTED)

    def writelines(self: inout[Self], lines: list[str]) -> None:
        for line in lines:
            self.write(line)

    def read(self: inout[Self], size: int | None = None) -> str:
        raise OSError(UNSUPPORTED)

    def readline(self: inout[Self], size: int | None = None) -> str:
        raise OSError(UNSUPPORTED)

    def readlines(self: inout[Self]) -> list[str]:
        return [line for line in text_lines(self)]


def text_lines(file: inout[TextIO]) -> Iterator[str]:
    line = file.readline()
    while line != "":
        yield line
        line = file.readline()


class BinaryIO:
    def __init__(self) -> None:
        self.shut: bool = False

    @property
    def name(self) -> str:
        raise AttributeError("'_io.BytesIO' object has no attribute 'name'")

    @property
    def closed(self) -> bool:
        return self.shut

    def close(self: inout[Self]) -> None:
        self.shut = True

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def readable(self) -> bool:
        return True

    def writable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def isatty(self) -> bool:
        return False

    def fileno(self) -> int:
        raise OSError("fileno")

    def flush(self: inout[Self]) -> None:
        raise OSError(UNSUPPORTED)

    def tell(self: inout[Self]) -> int:
        raise OSError(UNSUPPORTED)

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        raise OSError(UNSUPPORTED)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        raise OSError(UNSUPPORTED)

    def write(self: inout[Self], s: bytes) -> int:
        raise OSError(UNSUPPORTED)

    def writelines(self: inout[Self], lines: list[bytes]) -> None:
        for line in lines:
            self.write(line)

    def read(self: inout[Self], size: int | None = None) -> bytes:
        raise OSError(UNSUPPORTED)

    def readline(self: inout[Self], size: int | None = None) -> bytes:
        raise OSError(UNSUPPORTED)

    def readlines(self: inout[Self]) -> list[bytes]:
        return [line for line in byte_lines(self)]


def byte_lines(file: inout[BinaryIO]) -> Iterator[bytes]:
    line = file.readline()
    while line != b"":
        yield line
        line = file.readline()


class TextIOWrapper(TextIO):
    def __init__(self, handle: own[ttw__text_file]) -> None:
        self.handle: ttw__text_file = handle
        self.shut: bool = False

    def __repr__(self) -> str:
        return "<_io.TextIOWrapper>"

    @property
    def name(self) -> str:
        return self.handle.ttw__name()

    def close(self: inout[Self]) -> None:
        self.shut = True
        self.handle.close()

    def readable(self) -> bool:
        return self.handle.readable()

    def writable(self) -> bool:
        return self.handle.writable()

    def seekable(self) -> bool:
        return self.handle.seekable()

    def isatty(self) -> bool:
        return self.handle.isatty()

    def fileno(self) -> int:
        return self.handle.fileno()

    def flush(self: inout[Self]) -> None:
        self.handle.flush()

    def tell(self: inout[Self]) -> int:
        return self.handle.tell()

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        return self.handle.seek(offset, whence)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        return self.handle.truncate() if size is None else self.handle.truncate(size)

    def write(self: inout[Self], s: str) -> int:
        return self.handle.write(s)

    def read(self: inout[Self], size: int | None = None) -> str:
        return self.handle.read() if size is None else self.handle.read(size)

    def readline(self: inout[Self], size: int | None = None) -> str:
        return self.handle.readline() if size is None else self.handle.readline(size)

    def readlines(self: inout[Self]) -> list[str]:
        return self.handle.readlines()

    def __iter__(self: inout[Self]) -> Iterator[str]:
        while True:
            line = self.handle.readline()
            if len(line) == 0:
                return
            yield line


class BufferedReader(BinaryIO):
    def __init__(self, handle: own[ttw__byte_file]) -> None:
        self.handle: ttw__byte_file = handle
        self.shut: bool = False

    def __repr__(self) -> str:
        return "<_io.BufferedReader>"

    @property
    def name(self) -> str:
        return self.handle.ttw__name()

    def close(self: inout[Self]) -> None:
        self.shut = True
        self.handle.close()

    def readable(self) -> bool:
        return self.handle.readable()

    def writable(self) -> bool:
        return self.handle.writable()

    def seekable(self) -> bool:
        return self.handle.seekable()

    def isatty(self) -> bool:
        return self.handle.isatty()

    def fileno(self) -> int:
        return self.handle.fileno()

    def flush(self: inout[Self]) -> None:
        self.handle.flush()

    def tell(self: inout[Self]) -> int:
        return self.handle.tell()

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        return self.handle.seek(offset, whence)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        return self.handle.truncate() if size is None else self.handle.truncate(size)

    def write(self: inout[Self], s: bytes) -> int:
        return self.handle.write(s)

    def read(self: inout[Self], size: int | None = None) -> bytes:
        return self.handle.read() if size is None else self.handle.read(size)

    def readline(self: inout[Self], size: int | None = None) -> bytes:
        return self.handle.readline() if size is None else self.handle.readline(size)

    def readlines(self: inout[Self]) -> list[bytes]:
        return self.handle.readlines()

    def __iter__(self: inout[Self]) -> Iterator[bytes]:
        while True:
            line = self.handle.readline()
            if len(line) == 0:
                return
            yield line


def TextIO__opened(handle: own[ttw__text_file]) -> TextIO:
    return TextIOWrapper(handle)


def BinaryIO__opened(handle: own[ttw__byte_file]) -> BinaryIO:
    return BufferedReader(handle)


class StringIO(TextIO):
    def __init__(self, initial_value: str = "", newline: str | None = "\n") -> None:
        if newline is None or newline != "\n":
            raise NotImplementedError('typethon keeps the text of a StringIO as written, which is newline="\\n"')
        self.text: str = initial_value
        self.tail: list[str] = []
        self.size: int = len(initial_value)
        self.pos: int = 0
        self.shut: bool = False

    def check(self) -> None:
        if self.shut:
            raise ValueError("I/O operation on closed file")

    def flat(self: inout[Self]) -> None:
        if len(self.tail) > 0:
            self.text = self.text + "".join(self.tail)
            self.tail = []

    def __enter__(self) -> Self:
        self.check()
        return self

    def readable(self) -> bool:
        self.check()
        return True

    def writable(self) -> bool:
        self.check()
        return True

    def seekable(self) -> bool:
        self.check()
        return True

    def isatty(self) -> bool:
        self.check()
        return False

    def flush(self: inout[Self]) -> None:
        self.check()

    def tell(self: inout[Self]) -> int:
        self.check()
        return self.pos

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        self.check()
        if whence == 0:
            if offset < 0:
                raise ValueError(f"Negative seek position {offset}")
            self.pos = offset
        elif whence == 1:
            if offset != 0:
                raise OSError("Can't do nonzero cur-relative seeks")
        elif whence == 2:
            if offset != 0:
                raise OSError("Can't do nonzero cur-relative seeks")
            self.pos = self.size
        else:
            raise ValueError(f"Invalid whence ({whence}, should be 0, 1 or 2)")
        return self.pos

    def write(self: inout[Self], s: str) -> int:
        self.check()
        n = len(s)
        if n == 0:
            return 0
        if self.pos == self.size:
            self.tail.append(s)
            self.size += n
        else:
            self.flat()
            if self.pos > self.size:
                self.text = self.text + "\0" * (self.pos - self.size) + s
            else:
                self.text = self.text[: self.pos] + s + self.text[self.pos + n :]
            self.size = len(self.text)
        self.pos += n
        return n

    def writelines(self: inout[Self], lines: list[str]) -> None:
        self.check()
        for line in lines:
            self.write(line)

    def getvalue(self) -> str:
        self.check()
        return self.text + "".join(self.tail) if self.tail else self.text

    def read(self: inout[Self], size: int | None = None) -> str:
        self.check()
        self.flat()
        if self.pos >= self.size:
            return ""
        end = self.size
        if size is not None and size >= 0 and self.pos + size < end:
            end = self.pos + size
        out = self.text[self.pos : end]
        self.pos = end
        return out

    def readline(self: inout[Self], size: int | None = None) -> str:
        self.check()
        self.flat()
        if self.pos >= self.size:
            return ""
        found = self.text.find("\n", self.pos)
        end = self.size if found < 0 else found + 1
        if size is not None and size >= 0 and self.pos + size < end:
            end = self.pos + size
        out = self.text[self.pos : end]
        self.pos = end
        return out

    def readlines(self: inout[Self]) -> list[str]:
        self.check()
        out: list[str] = []
        line = self.readline()
        while line != "":
            out.append(line)
            line = self.readline()
        return out

    def __iter__(self: inout[Self]) -> Iterator[str]:
        self.check()
        for line in self.readlines():
            yield line

    def truncate(self: inout[Self], size: int | None = None) -> int:
        self.check()
        cut = self.pos if size is None else size
        if cut < 0:
            raise ValueError(f"Negative size value {cut}")
        self.flat()
        if cut < self.size:
            self.text = self.text[:cut]
            self.size = cut
        return cut


class BytesIO(BinaryIO):
    def __init__(self, initial_bytes: bytes = b"") -> None:
        self.data: bytes = initial_bytes
        self.tail: list[bytes] = []
        self.size: int = len(initial_bytes)
        self.pos: int = 0
        self.shut: bool = False

    def check(self) -> None:
        if self.shut:
            raise ValueError("I/O operation on closed file.")

    def flat(self: inout[Self]) -> None:
        if len(self.tail) > 0:
            self.data = self.data + b"".join(self.tail)
            self.tail = []

    def __enter__(self) -> Self:
        self.check()
        return self

    def readable(self) -> bool:
        self.check()
        return True

    def writable(self) -> bool:
        self.check()
        return True

    def seekable(self) -> bool:
        self.check()
        return True

    def isatty(self) -> bool:
        self.check()
        return False

    def flush(self: inout[Self]) -> None:
        self.check()

    def tell(self: inout[Self]) -> int:
        self.check()
        return self.pos

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        self.check()
        if whence == 0:
            if offset < 0:
                raise ValueError(f"negative seek value {offset}")
            self.pos = offset
        elif whence == 1:
            self.pos = max(0, self.pos + offset)
        elif whence == 2:
            self.pos = max(0, self.size + offset)
        else:
            raise ValueError(f"invalid whence ({whence}, should be 0, 1 or 2)")
        return self.pos

    def write(self: inout[Self], s: bytes) -> int:
        self.check()
        n = len(s)
        if n == 0:
            return 0
        if self.pos == self.size:
            self.tail.append(s)
            self.size += n
        else:
            self.flat()
            gap = bytes(max(0, self.pos - self.size))
            self.data = self.data[: self.pos] + gap + s + self.data[self.pos + n :]
            self.size = len(self.data)
        self.pos += n
        return n

    def writelines(self: inout[Self], lines: list[bytes]) -> None:
        self.check()
        for line in lines:
            self.write(line)

    def getvalue(self) -> bytes:
        self.check()
        return self.data + b"".join(self.tail) if self.tail else self.data

    def read(self: inout[Self], size: int | None = None) -> bytes:
        self.check()
        self.flat()
        if self.pos >= self.size:
            return b""
        end = self.size
        if size is not None and size >= 0 and self.pos + size < end:
            end = self.pos + size
        out = self.data[self.pos : end]
        self.pos = end
        return out

    def readline(self: inout[Self], size: int | None = None) -> bytes:
        self.check()
        self.flat()
        if self.pos >= self.size:
            return b""
        rest = self.data[self.pos :]
        found = rest.find(b"\n")
        end = self.size if found < 0 else self.pos + found + 1
        if size is not None and size >= 0 and self.pos + size < end:
            end = self.pos + size
        out = self.data[self.pos : end]
        self.pos = end
        return out

    def readlines(self: inout[Self]) -> list[bytes]:
        self.check()
        out: list[bytes] = []
        line = self.readline()
        while len(line) > 0:
            out.append(line)
            line = self.readline()
        return out

    def __iter__(self: inout[Self]) -> Iterator[bytes]:
        self.check()
        for line in self.readlines():
            yield line

    def truncate(self: inout[Self], size: int | None = None) -> int:
        self.check()
        cut = self.pos if size is None else size
        if cut < 0:
            raise ValueError(f"negative size value {cut}")
        self.flat()
        if cut < self.size:
            self.data = self.data[:cut]
            self.size = cut
        return cut


__all__ = [
    "BinaryIO",
    "BinaryIO__opened",
    "BufferedReader",
    "BytesIO",
    "StringIO",
    "TextIO",
    "TextIOWrapper",
    "TextIO__opened",
]
