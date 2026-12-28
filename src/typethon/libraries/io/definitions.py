from __future__ import annotations

from collections.abc import Iterator
from typing import Self

from typethon import inout, own

UNSUPPORTED = "the file has no such operation"


class TextIO:
    def __init__(self) -> None:
        self.ttw__shut: bool = False

    @property
    def name(self) -> str:
        raise AttributeError("'_io.StringIO' object has no attribute 'name'")

    @property
    def closed(self) -> bool:
        return self.ttw__shut

    def close(self: inout[Self]) -> None:
        self.ttw__shut = True

    def ttw__check(self) -> None:
        if self.ttw__shut:
            raise ValueError("I/O operation on closed file.")

    def __enter__(self) -> Self:
        self.ttw__check()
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
        raise UnsupportedOperation("fileno")

    def flush(self: inout[Self]) -> None:
        raise UnsupportedOperation(UNSUPPORTED)

    def tell(self: inout[Self]) -> int:
        raise UnsupportedOperation(UNSUPPORTED)

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        raise UnsupportedOperation(UNSUPPORTED)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        raise UnsupportedOperation(UNSUPPORTED)

    def write(self: inout[Self], s: str) -> int:
        raise UnsupportedOperation(UNSUPPORTED)

    def writelines(self: inout[Self], lines: list[str]) -> None:
        self.ttw__check()
        for line in lines:
            self.write(line)

    def ttw__redirect(self: inout[Self]) -> ttw__printed:
        raise UnsupportedOperation("not writable")

    def read(self: inout[Self], size: int | None = None) -> str:
        raise UnsupportedOperation(UNSUPPORTED)

    def readline(self: inout[Self], size: int | None = None) -> str:
        raise UnsupportedOperation(UNSUPPORTED)

    def readlines(self: inout[Self]) -> list[str]:
        return [line for line in text_lines(self)]


def text_lines(file: inout[TextIO]) -> Iterator[str]:
    line = file.readline()
    while line != "":
        yield line
        line = file.readline()


class BinaryIO:
    def __init__(self) -> None:
        self.ttw__shut: bool = False

    @property
    def name(self) -> str:
        raise AttributeError("'_io.BytesIO' object has no attribute 'name'")

    @property
    def closed(self) -> bool:
        return self.ttw__shut

    def close(self: inout[Self]) -> None:
        self.ttw__shut = True

    def ttw__check(self) -> None:
        if self.ttw__shut:
            raise ValueError("I/O operation on closed file.")

    def __enter__(self) -> Self:
        self.ttw__check()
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
        raise UnsupportedOperation("fileno")

    def flush(self: inout[Self]) -> None:
        raise UnsupportedOperation(UNSUPPORTED)

    def tell(self: inout[Self]) -> int:
        raise UnsupportedOperation(UNSUPPORTED)

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        raise UnsupportedOperation(UNSUPPORTED)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        raise UnsupportedOperation(UNSUPPORTED)

    def write(self: inout[Self], s: bytes) -> int:
        raise UnsupportedOperation(UNSUPPORTED)

    def writelines(self: inout[Self], lines: list[bytes]) -> None:
        self.ttw__check()
        for line in lines:
            self.write(line)

    def read(self: inout[Self], size: int | None = None) -> bytes:
        raise UnsupportedOperation(UNSUPPORTED)

    def readline(self: inout[Self], size: int | None = None) -> bytes:
        raise UnsupportedOperation(UNSUPPORTED)

    def readlines(self: inout[Self]) -> list[bytes]:
        return [line for line in byte_lines(self)]


def byte_lines(file: inout[BinaryIO]) -> Iterator[bytes]:
    line = file.readline()
    while line != b"":
        yield line
        line = file.readline()


class TextIOWrapper(TextIO):
    def __init__(self, *, ttw__handle: own[ttw__text_file]) -> None:
        self.ttw__handle: ttw__text_file = ttw__handle
        self.ttw__shut: bool = False

    def __repr__(self) -> str:
        return "<_io.TextIOWrapper>"

    @property
    def name(self) -> str:
        return self.ttw__handle.ttw__name()

    def close(self: inout[Self]) -> None:
        self.ttw__shut = True
        self.ttw__handle.close()

    def readable(self) -> bool:
        return self.ttw__handle.readable()

    def writable(self) -> bool:
        return self.ttw__handle.writable()

    def seekable(self) -> bool:
        return self.ttw__handle.seekable()

    def isatty(self) -> bool:
        return self.ttw__handle.isatty()

    def fileno(self) -> int:
        return self.ttw__handle.fileno()

    def flush(self: inout[Self]) -> None:
        self.ttw__handle.flush()

    def tell(self: inout[Self]) -> int:
        return self.ttw__handle.tell()

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        return self.ttw__handle.seek(offset, whence)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        return self.ttw__handle.truncate() if size is None else self.ttw__handle.truncate(size)

    def write(self: inout[Self], s: str) -> int:
        return self.ttw__handle.write(s)

    def ttw__redirect(self: inout[Self]) -> ttw__printed:
        return ttw__native_sink_file(self.ttw__handle)

    def read(self: inout[Self], size: int | None = None) -> str:
        return self.ttw__handle.read() if size is None else self.ttw__handle.read(size)

    def readline(self: inout[Self], size: int | None = None) -> str:
        return self.ttw__handle.readline() if size is None else self.ttw__handle.readline(size)

    def readlines(self: inout[Self]) -> list[str]:
        return self.ttw__handle.readlines()

    def __iter__(self: inout[Self]) -> Iterator[str]:
        while True:
            line = self.ttw__handle.readline()
            if len(line) == 0:
                return
            yield line


class BufferedReader(BinaryIO):
    def __init__(self, *, ttw__handle: own[ttw__byte_file]) -> None:
        self.ttw__handle: ttw__byte_file = ttw__handle
        self.ttw__shut: bool = False

    def __repr__(self) -> str:
        return "<_io.BufferedReader>"

    @property
    def name(self) -> str:
        return self.ttw__handle.ttw__name()

    def close(self: inout[Self]) -> None:
        self.ttw__shut = True
        self.ttw__handle.close()

    def readable(self) -> bool:
        return self.ttw__handle.readable()

    def writable(self) -> bool:
        return self.ttw__handle.writable()

    def seekable(self) -> bool:
        return self.ttw__handle.seekable()

    def isatty(self) -> bool:
        return self.ttw__handle.isatty()

    def fileno(self) -> int:
        return self.ttw__handle.fileno()

    def flush(self: inout[Self]) -> None:
        self.ttw__handle.flush()

    def tell(self: inout[Self]) -> int:
        return self.ttw__handle.tell()

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        return self.ttw__handle.seek(offset, whence)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        return self.ttw__handle.truncate() if size is None else self.ttw__handle.truncate(size)

    def write(self: inout[Self], s: bytes) -> int:
        return self.ttw__handle.write(s)

    def read(self: inout[Self], size: int | None = None) -> bytes:
        return self.ttw__handle.read() if size is None else self.ttw__handle.read(size)

    def readline(self: inout[Self], size: int | None = None) -> bytes:
        return self.ttw__handle.readline() if size is None else self.ttw__handle.readline(size)

    def readlines(self: inout[Self]) -> list[bytes]:
        return self.ttw__handle.readlines()

    def __iter__(self: inout[Self]) -> Iterator[bytes]:
        while True:
            line = self.ttw__handle.readline()
            if len(line) == 0:
                return
            yield line


def TextIO__opened(handle: own[ttw__text_file]) -> TextIO:
    return TextIOWrapper(ttw__handle=handle)


def BinaryIO__opened(handle: own[ttw__byte_file]) -> BinaryIO:
    return BufferedReader(ttw__handle=handle)


def overlaid(text: str, at: int, s: str) -> str:
    if at > len(text):
        return text + "\0" * (at - len(text)) + s
    return text[:at] + s + text[at + len(s) :]


class StringIO(TextIO):
    def __init__(self, initial_value: str = "", newline: str | None = "\n") -> None:
        if newline is None or newline not in ("", "\n"):
            raise NotImplementedError('a StringIO of typethon takes newline="" or newline="\\n"')
        self.ttw__universal: bool = newline == ""
        self.ttw__text: str = initial_value
        self.ttw__tail: list[str] = []
        self.ttw__size: int = len(initial_value)
        self.ttw__pos: int = 0
        self.ttw__shut: bool = False
        self.ttw__late: ttw__printed = ttw__native_sink_none()

    def ttw__check(self) -> None:
        if self.ttw__shut:
            raise ValueError("I/O operation on closed file")

    def ttw__flat(self: inout[Self]) -> None:
        if len(self.ttw__tail) > 0:
            self.ttw__text = self.ttw__text + "".join(self.ttw__tail)
            self.ttw__tail = []

    def ttw__put(self: inout[Self], s: str) -> None:
        n = len(s)
        if n == 0:
            return
        if self.ttw__pos == self.ttw__size:
            self.ttw__tail.append(s)
            self.ttw__size += n
        else:
            self.ttw__flat()
            self.ttw__text = overlaid(self.ttw__text, self.ttw__pos, s)
            self.ttw__size = len(self.ttw__text)
        self.ttw__pos += n

    def ttw__take(self: inout[Self]) -> None:
        self.ttw__check()
        self.ttw__put(ttw__native_sink_taken(self.ttw__late))

    def ttw__redirect(self: inout[Self]) -> ttw__printed:
        self.ttw__check()
        return ttw__native_sink_enter(self.ttw__late)

    def close(self: inout[Self]) -> None:
        self.ttw__shut = True
        ttw__native_sink_shut(self.ttw__late)

    def readable(self) -> bool:
        self.ttw__check()
        return True

    def writable(self) -> bool:
        self.ttw__check()
        return True

    def seekable(self) -> bool:
        self.ttw__check()
        return True

    def isatty(self) -> bool:
        self.ttw__check()
        return False

    def flush(self: inout[Self]) -> None:
        self.ttw__check()

    def tell(self: inout[Self]) -> int:
        self.ttw__take()
        return self.ttw__pos

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        self.ttw__take()
        if whence == 0:
            if offset < 0:
                raise ValueError(f"Negative seek position {offset}")
            self.ttw__pos = offset
        elif whence == 1:
            if offset != 0:
                raise OSError("Can't do nonzero cur-relative seeks")
        elif whence == 2:
            if offset != 0:
                raise OSError("Can't do nonzero cur-relative seeks")
            self.ttw__pos = self.ttw__size
        else:
            raise ValueError(f"Invalid whence ({whence}, should be 0, 1 or 2)")
        return self.ttw__pos

    def write(self: inout[Self], s: str) -> int:
        self.ttw__take()
        self.ttw__put(s)
        return len(s)

    def getvalue(self) -> str:
        self.ttw__check()
        late = ttw__native_sink_seen(self.ttw__late)
        if late != "":
            return overlaid(self.ttw__text + "".join(self.ttw__tail), self.ttw__pos, late)
        return self.ttw__text + "".join(self.ttw__tail) if self.ttw__tail else self.ttw__text

    def read(self: inout[Self], size: int | None = None) -> str:
        self.ttw__take()
        self.ttw__flat()
        if self.ttw__pos >= self.ttw__size:
            return ""
        end = self.ttw__size
        if size is not None and size >= 0 and self.ttw__pos + size < end:
            end = self.ttw__pos + size
        out = self.ttw__text[self.ttw__pos : end]
        self.ttw__pos = end
        return out

    def ttw__line_end(self) -> int:
        found = self.ttw__text.find("\n", self.ttw__pos)
        end = self.ttw__size if found < 0 else found + 1
        cut = self.ttw__text.find("\r", self.ttw__pos, end) if self.ttw__universal else -1
        return end if cut < 0 or cut + 1 == found else cut + 1

    def readline(self: inout[Self], size: int | None = None) -> str:
        self.ttw__take()
        self.ttw__flat()
        if self.ttw__pos >= self.ttw__size:
            return ""
        end = self.ttw__line_end()
        if size is not None and size >= 0 and self.ttw__pos + size < end:
            end = self.ttw__pos + size
        out = self.ttw__text[self.ttw__pos : end]
        self.ttw__pos = end
        return out

    def readlines(self: inout[Self]) -> list[str]:
        self.ttw__check()
        out: list[str] = []
        line = self.readline()
        while line != "":
            out.append(line)
            line = self.readline()
        return out

    def __iter__(self: inout[Self]) -> Iterator[str]:
        self.ttw__check()
        line = self.readline()
        while line != "":
            yield line
            line = self.readline()

    def truncate(self: inout[Self], size: int | None = None) -> int:
        self.ttw__take()
        cut = self.ttw__pos if size is None else size
        if cut < 0:
            raise ValueError(f"Negative size value {cut}")
        self.ttw__flat()
        if cut < self.ttw__size:
            self.ttw__text = self.ttw__text[:cut]
            self.ttw__size = cut
        return cut


class BytesIO(BinaryIO):
    def __init__(self, initial_bytes: bytes = b"") -> None:
        self.ttw__data: bytes = initial_bytes
        self.ttw__tail: list[bytes] = []
        self.ttw__size: int = len(initial_bytes)
        self.ttw__pos: int = 0
        self.ttw__shut: bool = False

    def ttw__flat(self: inout[Self]) -> None:
        if len(self.ttw__tail) > 0:
            self.ttw__data = self.ttw__data + b"".join(self.ttw__tail)
            self.ttw__tail = []

    def readable(self) -> bool:
        self.ttw__check()
        return True

    def writable(self) -> bool:
        self.ttw__check()
        return True

    def seekable(self) -> bool:
        self.ttw__check()
        return True

    def isatty(self) -> bool:
        self.ttw__check()
        return False

    def flush(self: inout[Self]) -> None:
        self.ttw__check()

    def tell(self: inout[Self]) -> int:
        self.ttw__check()
        return self.ttw__pos

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        self.ttw__check()
        if whence == 0:
            if offset < 0:
                raise ValueError(f"negative seek value {offset}")
            self.ttw__pos = offset
        elif whence == 1:
            self.ttw__pos = max(0, self.ttw__pos + offset)
        elif whence == 2:
            self.ttw__pos = max(0, self.ttw__size + offset)
        else:
            raise ValueError(f"invalid whence ({whence}, should be 0, 1 or 2)")
        return self.ttw__pos

    def write(self: inout[Self], s: bytes) -> int:
        self.ttw__check()
        n = len(s)
        if n == 0:
            return 0
        if self.ttw__pos == self.ttw__size:
            self.ttw__tail.append(s)
            self.ttw__size += n
        else:
            self.ttw__flat()
            gap = bytes(max(0, self.ttw__pos - self.ttw__size))
            self.ttw__data = self.ttw__data[: self.ttw__pos] + gap + s + self.ttw__data[self.ttw__pos + n :]
            self.ttw__size = len(self.ttw__data)
        self.ttw__pos += n
        return n

    def getvalue(self) -> bytes:
        self.ttw__check()
        return self.ttw__data + b"".join(self.ttw__tail) if self.ttw__tail else self.ttw__data

    def read(self: inout[Self], size: int | None = None) -> bytes:
        self.ttw__check()
        self.ttw__flat()
        if self.ttw__pos >= self.ttw__size:
            return b""
        end = self.ttw__size
        if size is not None and size >= 0 and self.ttw__pos + size < end:
            end = self.ttw__pos + size
        out = self.ttw__data[self.ttw__pos : end]
        self.ttw__pos = end
        return out

    def readline(self: inout[Self], size: int | None = None) -> bytes:
        self.ttw__check()
        self.ttw__flat()
        if self.ttw__pos >= self.ttw__size:
            return b""
        found = self.ttw__data.find(b"\n", self.ttw__pos)
        end = self.ttw__size if found < 0 else found + 1
        if size is not None and size >= 0 and self.ttw__pos + size < end:
            end = self.ttw__pos + size
        out = self.ttw__data[self.ttw__pos : end]
        self.ttw__pos = end
        return out

    def readlines(self: inout[Self]) -> list[bytes]:
        self.ttw__check()
        out: list[bytes] = []
        line = self.readline()
        while len(line) > 0:
            out.append(line)
            line = self.readline()
        return out

    def __iter__(self: inout[Self]) -> Iterator[bytes]:
        self.ttw__check()
        line = self.readline()
        while len(line) > 0:
            yield line
            line = self.readline()

    def truncate(self: inout[Self], size: int | None = None) -> int:
        self.ttw__check()
        cut = self.ttw__pos if size is None else size
        if cut < 0:
            raise ValueError(f"negative size value {cut}")
        self.ttw__flat()
        if cut < self.ttw__size:
            self.ttw__data = self.ttw__data[:cut]
            self.ttw__size = cut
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
