from __future__ import annotations

from collections.abc import Iterator
from typing import Final, Self

from typethon import inout, own
from typethon.libraries.io.definitions import BinaryIO, TextIO


class BadGzipFile(OSError):
    pass


class error(Exception):
    pass


class struct_error(Exception):
    pass


SYSTEM_BYTE: int = 0
STAMPED: int = 0
OWN_HEADER: int = 0
PYTHON: Final = 311
LONGEST: Final = 1 << 60


def compress(data: bytes, compresslevel: int = 9, *, mtime: int | None = None) -> bytes:
    if mtime is None:
        return stamped(data, compresslevel, ttw__native_fs_clock())
    return stamped(data, compresslevel, mtime)


def compress_plain(data: bytes, compresslevel: int = 9) -> bytes:
    return stamped(data, compresslevel, ttw__native_fs_clock() if STAMPED == 1 else 0)


def stamped(data: bytes, compresslevel: int, stamp: int) -> bytes:
    if stamp < 0 and PYTHON < 312:
        raise struct_error("argument out of range")
    if stamp < 0 or stamp >= 1 << 32:
        raise struct_error("'L' format requires 0 <= number <= 4294967295")
    if compresslevel < -1 or compresslevel > 9:
        raise error("Bad compression level")
    raw = ttw__native_fs_zlib_deflate(data, compresslevel, 31)
    when = bytes([stamp & 255, (stamp >> 8) & 255, (stamp >> 16) & 255, (stamp >> 24) & 255])
    system = raw[9:10] if stamp == 0 and SYSTEM_BYTE == 1 else b"\xff"
    speed = b"\x00" if compresslevel == 0 and stamp != 0 and OWN_HEADER == 1 else raw[8:9]
    return raw[:4] + when + speed + system + raw[10:]


def number(data: bytes) -> int:
    return sum(byte << (8 * at) for at, byte in enumerate(data))


def reach(data: bytes, at: int) -> int:
    if at > len(data):
        raise EOFError("Compressed file ended before the end-of-stream marker was reached")
    return at


def text_end(data: bytes, at: int) -> int:
    end = data.find(b"\x00", at)
    return len(data) if end < 0 else end + 1


def header_end(data: bytes) -> int:
    if data[:2] != b"\x1f\x8b":
        raise BadGzipFile(f"Not a gzipped file ({data[:2]!r})")
    at = reach(data, 10)
    if data[2] != 8:
        raise BadGzipFile("Unknown compression method")
    flags = data[3]
    if flags & 4 != 0:
        at = reach(data, at + 2)
        at = reach(data, at + number(data[at - 2 : at]))
    if flags & 8 != 0:
        at = text_end(data, at)
    if flags & 16 != 0:
        at = text_end(data, at)
    return reach(data, at + 2) if flags & 2 != 0 else at


def decompress(data: bytes) -> bytes:
    return unpacked(data, False)


def unpacked(data: bytes, from_file: bool) -> bytes:
    out: list[bytes] = []
    rest = data
    while len(rest) > 0:
        packed = rest[header_end(rest) :]
        chunk = ttw__native_fs_zlib_inflate(packed, 0, -15, -1)
        status = ttw__native_fs_zlib_status()
        if status != 0 and status != -5:
            raise error(f"Error {status} while decompressing data: {ttw__native_fs_zlib_message()}")
        tail = packed[ttw__native_fs_zlib_used() :]
        reach(tail, 8 if status == 0 else len(tail) + 1)
        stored = number(tail[:4])
        found = ttw__native_fs_zlib_crc32(chunk, 0)
        if stored != found:
            raise BadGzipFile("CRC check failed" + (f" {hex(stored)} != {hex(found)}" if from_file else ""))
        if number(tail[4:8]) != len(chunk) & 0xFFFFFFFF:
            raise BadGzipFile("Incorrect length of data produced")
        out.append(chunk)
        rest = tail[8:].lstrip(b"\x00")
    return b"".join(out)


def with_line_ends(body: bytes, newline: str | None) -> bytes:
    if b"\r" not in body or (newline is not None and newline == "\n"):
        return body
    joined = body.replace(b"\r\n", b"\n")
    if newline is None:
        return joined.replace(b"\r", b"\n")
    if b"\r" in joined:
        raise NotImplementedError('typethon does not end a line at a lone "\\r" with newline=""')
    return body


class GzipFile(BinaryIO):
    def __init__(self, *, ttw__packed: bytes, ttw__name: str, ttw__newline: str | None = "\n") -> None:
        self.ttw__packed: bytes | None = ttw__packed
        self.ttw__label: str = ttw__name
        self.ttw__newline: str | None = ttw__newline
        self.ttw__body: bytes = b""
        self.ttw__at: int = 0
        self.ttw__shut: bool = False

    @property
    def name(self) -> str:
        return self.ttw__label

    def ttw__check(self) -> None:
        if self.ttw__shut:
            raise ValueError("I/O operation on closed file")

    def ttw__load(self: inout[Self]) -> None:
        self.ttw__check()
        packed = self.ttw__packed
        if packed is not None:
            self.ttw__body = with_line_ends(unpacked(packed, True), self.ttw__newline)
            self.ttw__packed = None

    def ttw__taken(self: inout[Self], end: int) -> bytes:
        start = self.ttw__at
        self.ttw__at = end
        return self.ttw__body[start:end]

    def writable(self) -> bool:
        return False

    def flush(self: inout[Self]) -> None:
        self.ttw__check()

    def write(self: inout[Self], s: bytes) -> int:
        self.ttw__check()
        raise OSError("[Errno 9] write() on read-only GzipFile object")

    def tell(self: inout[Self]) -> int:
        self.ttw__check()
        return self.ttw__at

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        self.ttw__load()
        if whence < 0 or whence > 2:
            raise ValueError(f"whence value {whence} unsupported")
        size = len(self.ttw__body)
        base = 0 if whence == 0 else self.ttw__at if whence == 1 else size
        self.ttw__at = min(max(base + offset, 0), size)
        return self.ttw__at

    def read(self: inout[Self], size: int | None = None) -> bytes:
        self.ttw__load()
        left = len(self.ttw__body) - self.ttw__at
        return self.ttw__taken(self.ttw__at + (left if size is None or size < 0 else min(size, left)))

    def readline(self: inout[Self], size: int | None = None) -> bytes:
        self.ttw__load()
        found = self.ttw__body.find(b"\n", self.ttw__at)
        end = len(self.ttw__body) if found < 0 else found + 1
        return self.ttw__taken(end if size is None or size < 0 else min(end, self.ttw__at + min(size, end)))

    def readlines(self: inout[Self]) -> list[bytes]:
        lines: list[bytes] = []
        line = self.readline()
        while len(line) > 0:
            lines.append(line)
            line = self.readline()
        return lines

    def __iter__(self: inout[Self]) -> Iterator[bytes]:
        while True:
            line = self.readline()
            if len(line) == 0:
                return
            yield line


def characters_end(chunk: bytes, count: int) -> int:
    seen = 0
    for at, byte in enumerate(chunk):
        if byte & 192 != 128:
            if seen == count:
                return at
            seen += 1
    return len(chunk)


class GzipText(TextIO):
    def __init__(self, *, ttw__file: own[GzipFile]) -> None:
        self.ttw__file: GzipFile = ttw__file
        self.ttw__shut: bool = False

    @property
    def name(self) -> str:
        return self.ttw__file.name

    def ttw__check(self) -> None:
        if self.ttw__shut:
            raise ValueError("I/O operation on closed file.")

    def ttw__cut(self: inout[Self], chunk: bytes, count: int) -> str:
        end = characters_end(chunk, count)
        self.ttw__file.seek(end - len(chunk), 1)
        return chunk[:end].decode()

    def close(self: inout[Self]) -> None:
        self.ttw__shut = True
        self.ttw__file.close()

    def writable(self) -> bool:
        return False

    def flush(self: inout[Self]) -> None:
        self.ttw__check()

    def write(self: inout[Self], s: str) -> int:
        self.ttw__check()
        raise UnsupportedOperation("not writable")

    def tell(self: inout[Self]) -> int:
        self.ttw__check()
        return self.ttw__file.tell()

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        self.ttw__check()
        if whence < 0 or whence > 2:
            raise ValueError(f"invalid whence ({whence}, should be 0, 1 or 2)")
        if whence != 0 and offset != 0:
            raise UnsupportedOperation(f"can't do nonzero {'cur' if whence == 1 else 'end'}-relative seeks")
        if offset < 0:
            raise ValueError(f"negative seek position {offset}")
        return self.ttw__file.seek(offset, whence)

    def read(self: inout[Self], size: int | None = None) -> str:
        self.ttw__check()
        if size is None or size < 0:
            return self.ttw__file.read().decode()
        return self.ttw__cut(self.ttw__file.read(4 * min(size, LONGEST)), size)

    def readline(self: inout[Self], size: int | None = None) -> str:
        self.ttw__check()
        if size is None or size < 0:
            return self.ttw__file.readline().decode()
        return self.ttw__cut(self.ttw__file.readline(4 * min(size, LONGEST)), size)

    def readlines(self: inout[Self]) -> list[str]:
        lines: list[str] = []
        line = self.readline()
        while line != "":
            lines.append(line)
            line = self.readline()
        return lines

    def __iter__(self: inout[Self]) -> Iterator[str]:
        while True:
            line = self.readline()
            if line == "":
                return
            yield line


def open(filename: str, mode: str = "rb", compresslevel: int = 9) -> GzipFile:
    return GzipFile(ttw__packed=ttw__native_fs_read_bytes(filename), ttw__name=filename)


def open__text(
    filename: str, mode: str, compresslevel: int = 9, encoding: str | None = None, newline: str | None = None
) -> TextIO:
    packed = ttw__native_fs_read_bytes(filename)
    return GzipText(ttw__file=GzipFile(ttw__packed=packed, ttw__name=filename, ttw__newline=newline))


def GzipFile__of_path(filename: str, mode: str = "rb", compresslevel: int = 9) -> GzipFile:
    return GzipFile(ttw__packed=ttw__native_fs_read_bytes(filename), ttw__name=filename)


def GzipFile__from_buffer(
    *, fileobj: inout[BinaryIO], filename: str | None = None, mode: str = "rb", compresslevel: int = 9
) -> GzipFile:
    label = buffer_name(fileobj) if filename is None else filename
    return GzipFile(ttw__packed=fileobj.read(), ttw__name=label)


def buffer_name(fileobj: BinaryIO) -> str:
    try:
        return fileobj.name
    except AttributeError:
        return ""


__all__ = ["BadGzipFile", "GzipFile", "compress", "decompress", "open"]
