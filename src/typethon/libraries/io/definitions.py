from __future__ import annotations

from collections.abc import Iterator
from typing import Self

from typethon import inout


class StringIO:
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

    @property
    def closed(self) -> bool:
        return self.shut

    def close(self: inout[Self]) -> None:
        self.shut = True

    def __enter__(self) -> Self:
        self.check()
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.close()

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

    def flush(self) -> None:
        self.check()

    def tell(self) -> int:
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

    def getvalue(self: inout[Self]) -> str:
        self.check()
        self.flat()
        return self.text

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


class BytesIO:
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

    @property
    def closed(self) -> bool:
        return self.shut

    def close(self: inout[Self]) -> None:
        self.shut = True

    def __enter__(self) -> Self:
        self.check()
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.close()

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

    def flush(self) -> None:
        self.check()

    def tell(self) -> int:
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

    def write(self: inout[Self], b: bytes) -> int:
        self.check()
        n = len(b)
        if n == 0:
            return 0
        if self.pos == self.size:
            self.tail.append(b)
            self.size += n
        else:
            self.flat()
            gap = bytes(max(0, self.pos - self.size))
            self.data = self.data[: self.pos] + gap + b + self.data[self.pos + n :]
            self.size = len(self.data)
        self.pos += n
        return n

    def writelines(self: inout[Self], lines: list[bytes]) -> None:
        self.check()
        for line in lines:
            self.write(line)

    def getvalue(self: inout[Self]) -> bytes:
        self.check()
        self.flat()
        return self.data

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


__all__ = ["BytesIO", "StringIO"]
