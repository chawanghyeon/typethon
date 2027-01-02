from typing import Self

from _digests import Octets, octets
from _flows import Flow, adler32, crc32, packing, unpacking
from os import path
from struct import pack
from time import time
from typethon import inout, own
from zlib import Z_FINISH, Z_NO_FLUSH, Z_SYNC_FLUSH

__all__ = ["BadGzipFile", "GzipFile", "compress", "decompress", "open"]

ROOM = 524288
CHUNK = 8192
CUT_SHORT = "Compressed file ended before the end-of-stream marker was reached"


class BadGzipFile(OSError):
    pass


def compress(data: Octets, compresslevel: int = 9, *, mtime: int | float | None = 0) -> bytes:
    flow = packing(compresslevel, 31, 8, 0, "Bad compression level")
    made = flow.step(octets(data), Z_FINISH, -1)
    return made[:4] + pack("<LBB", int(time() if mtime is None else mtime), made[8], 255) + made[10:]


def decompress(data: Octets) -> bytes:
    source = Inflating(None, octets(data))
    made = source.all()
    source.is_closed = True
    return made


class Inflating(OpenFile):
    def __init__(self, source: Cell[OpenFile] | None, given: bytes) -> None:
        super().__init__(None, "r", -1, False)
        self.is_closed = False
        self.source: Cell[OpenFile] | None = source
        self.given: bytes = given
        self.flow: Flow | None = None
        self.sum: int = 0
        self.size: int = 0
        self.passed: int = 0
        self.mtime: int | None = None
        self.start: int = 0 if source is None else source.at().move(0, 1)

    def more(self: inout[Self]) -> bool:
        source = self.source
        if source is None:
            return False
        part = source.at().chunk(CHUNK)
        if len(part) == 0:
            source.at().forget()
            return False
        self.given += part
        return True

    def need(self: inout[Self], count: int) -> bytes:
        while len(self.given) < count:
            if not self.more():
                raise EOFError(CUT_SHORT)
        part = self.given[:count]
        self.given = self.given[count:]
        return part

    def skip_text(self: inout[Self]) -> None:
        while True:
            end = self.given.find(b"\0")
            if end >= 0:
                self.given = self.given[end + 1 :]
                return
            self.given = b""
            if not self.more():
                return

    def header(self: inout[Self]) -> bool:
        while len(self.given) < 2 and self.more():
            pass
        if len(self.given) == 0:
            return False
        start = self.given[:2]
        if start != b"\x1f\x8b":
            raise BadGzipFile(f"Not a gzipped file ({start!r})")
        head = self.need(10)
        if head[2] != 8:
            raise BadGzipFile("Unknown compression method")
        flags = head[3]
        self.mtime = int.from_bytes(head[4:8], "little")
        if flags & 4 != 0:
            self.need(int.from_bytes(self.need(2), "little"))
        if flags & 8 != 0:
            self.skip_text()
        if flags & 16 != 0:
            self.skip_text()
        if flags & 2 != 0:
            self.need(2)
        self.flow = unpacking(-15, "")
        self.sum = 0
        self.size = 0
        return True

    def trailer(self: inout[Self]) -> None:
        end = self.need(8)
        found = int.from_bytes(end[:4], "little")
        if found != self.sum:
            whole = "" if self.source is None else f" {hex(found)} != {hex(self.sum)}"
            raise BadGzipFile(f"CRC check failed{whole}")
        if int.from_bytes(end[4:], "little") != self.size & 0xFFFFFFFF:
            raise BadGzipFile("Incorrect length of data produced")
        self.flow = None
        while True:
            self.given = self.given.lstrip(b"\0")
            if len(self.given) > 0 or not self.more():
                return

    def taken_out(self: inout[Self], room: int) -> bytes:
        while True:
            if self.flow is None and not self.header():
                return b""
            if len(self.given) == 0:
                self.more()
            flow = self.flow
            if flow is None:
                return b""
            is_last = len(self.given) == 0
            made = flow.step(self.given, Z_SYNC_FLUSH, room)
            status = flow.status
            self.given = self.given[len(self.given) - flow.left :]
            if status not in (0, 1, -5):
                raise flow.wrong("while decompressing data")
            self.sum = crc32(made, self.sum)
            self.size += len(made)
            self.passed += len(made)
            if status == 1:
                self.trailer()
            elif is_last and len(made) == 0:
                raise EOFError(CUT_SHORT)
            if len(made) > 0:
                return made

    def pull(self: inout[Self], into: str, at: int, room: int) -> int:
        made = self.taken_out(room)
        raw_text_fill(into, at, made.held, 0, len(made))
        return len(made)

    def rest(self: inout[Self]) -> int:
        return CHUNK

    def move(self: inout[Self], by: int, whence: int) -> int:
        if whence == 2:
            while len(self.taken_out(ROOM)) > 0:
                pass
        wanted = max(by + (0 if whence == 0 else self.passed), 0)
        if wanted < self.passed:
            source = self.source
            if source is not None:
                source.at().seek(self.start, 0)
            self.given = b""
            self.flow = None
            self.passed = 0
        while self.passed < wanted:
            if len(self.taken_out(min(ROOM, wanted - self.passed))) == 0:
                break
        return self.passed

    def end(self: inout[Self]) -> int:
        self.source = None
        self.given = b""
        self.flow = None
        return 0

    def number(self) -> int:
        source = self.source
        return -1 if source is None else source.at().number()

    def must_be_open(self, text: str) -> None:
        super().must_be_open(text if text.endswith("file.") else "I/O operation on closed file")

    def must_write(self, text: str) -> None:
        if text.startswith("not "):
            raise UnsupportedOperation(text)
        raise os_error(9, f"{text}() on read-only GzipFile object", None)


class Deflating(OpenFile):
    def __init__(self, target: Cell[OpenFile], label: str, level: int, mtime: int | float | None) -> None:
        super().__init__(None, "w", ROOM, False)
        flow = packing(level, -15, 8, 0, "")
        self.is_closed = False
        self.target: Cell[OpenFile] | None = target
        self.flow: Flow = flow
        self.sum: int = 0
        self.passed: int = 0
        name = path.basename(label)
        name = name.removesuffix(".gz")
        letters = b""
        try:
            letters = name.encode("latin-1")
        except UnicodeEncodeError:
            pass
        when = int(time() if mtime is None else mtime)
        speed = 2 if level == 9 else 4 if level == 1 else 0
        flags = 0 if letters == b"" else 8
        target.at().write(b"\x1f\x8b\x08" + pack("<BLBB", flags, when, speed, 255) + letters + b"\0"[: flags // 8])

    def packed(self: inout[Self], data: bytes, flush: int) -> None:
        target = self.target
        if target is None:
            return
        made = self.flow.step(data, flush, -1)
        if len(made) > 0:
            target.at().write(made)

    def push(self: inout[Self], data: str, at: int, count: int) -> int:
        part = bytes(bytes_new(data, at, count))
        self.packed(part, Z_NO_FLUSH)
        self.sum = crc32(part, self.sum)
        self.passed += count
        return count

    def sync(self: inout[Self]) -> None:
        self.packed(b"", Z_SYNC_FLUSH)
        target = self.target
        if target is not None:
            target.at().flush()

    def move(self: inout[Self], by: int, whence: int) -> int:
        if whence == 2:
            raise ValueError("Seek from end not supported")
        wanted = by + (self.passed if whence == 1 else 0)
        if wanted < self.passed:
            raise OSError("Negative seek in write mode")
        while self.passed < wanted:
            part = b"\0" * min(wanted - self.passed, ROOM)
            self.push(part.held, 0, len(part))
        return self.passed

    def end(self: inout[Self]) -> int:
        self.packed(b"", Z_FINISH)
        target = self.target
        self.target = None
        if target is not None:
            target.at().write(pack("<LL", self.sum, self.passed & 0xFFFFFFFF))
        return 0

    def number(self) -> int:
        target = self.target
        return -1 if target is None else target.at().number()

    def must_be_open(self, text: str) -> None:
        super().must_be_open(text if text.endswith("file.") else "I/O operation on closed file")

    def must_read(self, text: str) -> None:
        if text.startswith("not "):
            raise UnsupportedOperation(text)
        raise os_error(9, f"{text}() on write-only GzipFile object", None)


def streamed(
    filename: AnyPath | None, mode: str, level: int, fileobj: BinaryIO | None, mtime: int | float | None
) -> OpenFile:
    if "t" in mode or "U" in mode or mode[:1] not in ("r", "w", "a", "x"):
        raise ValueError(f"Invalid mode: {mode!r}")
    if filename is None and fileobj is None:
        raise TypeError("expected str, bytes or os.PathLike object, not NoneType")
    source = cell(OpenFile(filename, mode, -1, True)) if fileobj is None else fileobj.stream()
    label = source.at().name if filename is None else fspath(filename)
    made: OpenFile = Inflating(source, b"") if mode.startswith("r") else Deflating(source, label, level, mtime)
    made.called(label, False, True)
    return made


class GzipFile(BinaryIO):
    def __init__(
        self,
        filename: AnyPath | None = None,
        mode: str | None = None,
        compresslevel: int = 9,
        fileobj: BinaryIO | None = None,
        mtime: int | float | None = None,
    ) -> None:
        how = "rb" if mode is None else mode
        super().__init__(streamed(filename, how, compresslevel, fileobj, mtime), how)

    def __repr__(self) -> str:
        return f"<gzip {self.name!r}>"

    @property
    def mode(self) -> str:
        return "rb" if self.readable() else "wb"

    @property
    def mtime(self) -> int | None:
        raw = self.stream().at()
        return raw.mtime if isinstance(raw, Inflating) else None


def opened[F: (AnyPath, BinaryIO)](
    filename: F, mode: str, level: int, fileobj: BinaryIO | None, mtime: int | float | None
) -> OpenFile:
    if isinstance(filename, BinaryIO):
        return streamed(None, mode, level, filename, mtime)
    else:
        return streamed(filename, mode, level, fileobj, mtime)


def open[F: (AnyPath, BinaryIO)](filename: F, mode: str = "rb", compresslevel: int = 9) -> GzipFile:
    if isinstance(filename, BinaryIO):
        return GzipFile(None, mode, compresslevel, filename)
    else:
        return GzipFile(filename, mode, compresslevel)


def open__text[F: (AnyPath, BinaryIO)](
    filename: F,
    mode: str,
    compresslevel: int = 9,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
) -> TextIO:
    must_be_text(-1, newline)
    raw = opened(filename, mode.replace("t", ""), compresslevel, None, None)
    return text_of_file(raw, mode, -1, encoding, errors, newline)
