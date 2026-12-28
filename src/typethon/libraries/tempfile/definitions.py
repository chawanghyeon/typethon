from __future__ import annotations

from collections.abc import Iterator
from typing import Generic, Self, TypeVar

from typethon import inout, own

N = TypeVar("N")
PYTHON: int = 0
BLOCK = 8192
CLOSED = "I/O operation on closed file."
SEEK_FIRST = "a change after a part of a long temporary file was read needs a `seek` first, as `f.seek(f.tell())`"
RAW_CLOSED = "I/O operation on closed file"
UNCLEANED: dict[str, bool] = {}
FOLDER: list[str] = []


def candidate() -> str:
    for name in ["TMPDIR", "TEMP", "TMP"]:
        value = ttw__native_fs_env(name)
        if value != "" and ttw__native_fs_kind(value, True) == 2:
            return value
    for value in ["/tmp", "/var/tmp", "/usr/tmp"]:
        if ttw__native_fs_kind(value, True) == 2:
            return value
    return ttw__native_fs_getcwd()


def absolute(text: str) -> str:
    full = text if text.startswith("/") else ttw__native_fs_getcwd() + "/" + text
    parts: list[str] = []
    for part in full.split("/"):
        if part == "..":
            if len(parts) > 0:
                parts.pop()
        elif part != "" and part != ".":
            parts.append(part)
    return "/" + "/".join(parts)


def gettempdir() -> str:
    if len(FOLDER) == 0:
        FOLDER.append(absolute(candidate()))
    return FOLDER[0]


def gettempprefix() -> str:
    return "tmp"


def random_path(suffix: str | None, prefix: str | None, base: str) -> str:
    head = "tmp" if prefix is None else prefix
    folder = "" if head.startswith("/") else base if base == "" or base.endswith("/") else base + "/"
    tail = "" if suffix is None else suffix
    return folder + head + ttw__native_fs_random_name(8) + tail


def mkdtemp(suffix: str | None = None, prefix: str | None = None, dir: str | None = None) -> str:
    base = gettempdir() if dir is None else dir if PYTHON < 312 else absolute(dir)
    for _ in range(100):
        path = random_path(suffix, prefix, base)
        made = True
        try:
            ttw__native_fs_mkdir(path, 448)
        except FileExistsError:
            made = False
        if made:
            return path if PYTHON < 312 else absolute(path)
    ttw__native_fs_refuse(17, "No usable temporary directory name found")


def noted(name: str) -> None:
    UNCLEANED[name] = True


def handled(name: str) -> bool:
    return UNCLEANED.pop(name, False)


class TemporaryDirectory:
    def __init__(
        self,
        suffix: str | None = None,
        prefix: str | None = None,
        dir: str | None = None,
        ignore_cleanup_errors: bool = False,
    ) -> None:
        self.name: str = mkdtemp(suffix, prefix, dir)
        self.ttw__ignore: bool = ignore_cleanup_errors
        noted(self.name)

    def __del__(self) -> None:
        if handled(self.name):
            ttw__native_fs_rmtree(self.name, self.ttw__ignore, True, True, True)

    def __enter__(self) -> str:
        return self.name

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.cleanup()

    def cleanup(self) -> None:
        if handled(self.name) or ttw__native_fs_kind(self.name, False) != 0:
            ttw__native_fs_rmtree(self.name, self.ttw__ignore, True, True, True)


class BytesFile(Generic[N]):
    def __init__(self, fd: int, name: own[N], path: str, mode: str) -> None:
        self.ttw__fd: int = fd
        self.name: N = name
        self.ttw__path: str = path
        self.ttw__reads: bool = "r" in mode or "+" in mode
        self.ttw__writes: bool = "r" not in mode or "+" in mode
        self.ttw__shut: bool = False
        self.ttw__pos: int = 0
        self.ttw__ahead: bytes = b""
        self.ttw__start: int = 0
        self.ttw__pending: list[bytes] = []
        self.ttw__held: int = 0

    @property
    def closed(self) -> bool:
        return self.ttw__shut

    def ttw__check(self, doing: str) -> None:
        if self.ttw__shut:
            raise ValueError(doing)

    def ttw__release(self) -> None:
        try:
            if self.ttw__held > 0:
                ttw__native_fs_fd_write(self.ttw__fd, b"".join(self.ttw__pending), self.ttw__pos - self.ttw__held)
        finally:
            ttw__native_fs_fd_close(self.ttw__fd)
            if self.ttw__path != "":
                ttw__native_fs_unlink(self.ttw__path)

    def close(self: inout[Self]) -> None:
        if not self.ttw__shut:
            self.ttw__shut = True
            self.ttw__release()

    def __enter__(self) -> Self:
        self.ttw__check(CLOSED)
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def __del__(self) -> None:
        if not self.ttw__shut:
            try:
                self.ttw__release()
            except OSError:
                pass

    def readable(self) -> bool:
        if self.ttw__reads:
            self.ttw__check(RAW_CLOSED)
        return self.ttw__reads

    def writable(self) -> bool:
        if self.ttw__writes:
            self.ttw__check(RAW_CLOSED)
        return self.ttw__writes

    def seekable(self) -> bool:
        self.ttw__check(RAW_CLOSED)
        return True

    def isatty(self) -> bool:
        self.ttw__check(RAW_CLOSED)
        return False

    def fileno(self) -> int:
        self.ttw__check(RAW_CLOSED)
        return self.ttw__fd

    def flush(self: inout[Self]) -> None:
        self.ttw__check("flush of closed file")
        if self.ttw__held > 0:
            ttw__native_fs_fd_write(self.ttw__fd, b"".join(self.ttw__pending), self.ttw__pos - self.ttw__held)
            self.ttw__pending = []
            self.ttw__held = 0

    def write(self: inout[Self], s: bytes) -> int:
        if not self.ttw__writes:
            raise UnsupportedOperation("write")
        self.ttw__check("write to closed file")
        self.ttw__ahead = b""
        self.ttw__pending.append(s)
        self.ttw__held += len(s)
        self.ttw__pos += len(s)
        if self.ttw__held >= BLOCK:
            self.flush()
        return len(s)

    def writelines(self: inout[Self], lines: list[bytes]) -> None:
        for line in lines:
            self.write(line)

    def ttw__left(self: inout[Self]) -> int:
        self.flush()
        return max(0, ttw__native_fs_fd_size(self.ttw__fd) - self.ttw__pos)

    def ttw__look(self: inout[Self], least: int) -> int:
        self.flush()
        at = self.ttw__pos - self.ttw__start
        have = max(0, len(self.ttw__ahead) - at)
        if have >= least:
            return at
        parts = [self.ttw__ahead[at:]] if have > 0 else []
        while have < least:
            got = ttw__native_fs_fd_read(self.ttw__fd, max(least - have, BLOCK), self.ttw__pos + have)
            if len(got) == 0:
                break
            parts.append(got)
            have += len(got)
        self.ttw__ahead = b"".join(parts)
        self.ttw__start = self.ttw__pos
        return 0

    def ttw__take(self: inout[Self], at: int, end: int) -> bytes:
        out = self.ttw__ahead[at:end]
        self.ttw__pos += len(out)
        return out

    def read(self: inout[Self], size: int | None = None) -> bytes:
        if not self.ttw__reads:
            raise UnsupportedOperation("read")
        self.ttw__check("read of closed file")
        most = self.ttw__left()
        if size is not None and size < -1:
            raise ValueError("read length must be non-negative or -1")
        if size is not None and size >= 0:
            most = min(size, most)
        at = self.ttw__look(most)
        return self.ttw__take(at, at + most)

    def readline(self: inout[Self], size: int | None = None) -> bytes:
        if not self.ttw__reads:
            raise UnsupportedOperation("read")
        self.ttw__check("readline of closed file")
        least = 1
        at = self.ttw__look(least)
        found = self.ttw__ahead.find(b"\n", at)
        while found < 0 and len(self.ttw__ahead) - at >= least:
            least = (len(self.ttw__ahead) - at) * 2
            at = self.ttw__look(least)
            found = self.ttw__ahead.find(b"\n", at)
        end = found + 1 if found >= 0 else len(self.ttw__ahead)
        if size is not None and size >= 0:
            end = min(end, at + size)
        return self.ttw__take(at, end)

    def readlines(self: inout[Self]) -> list[bytes]:
        out: list[bytes] = []
        line = self.readline()
        while len(line) > 0:
            out.append(line)
            line = self.readline()
        return out

    def __iter__(self: inout[Self]) -> Iterator[bytes]:
        line = self.readline()
        while len(line) > 0:
            yield line
            line = self.readline()

    def tell(self: inout[Self]) -> int:
        self.ttw__check(RAW_CLOSED)
        return self.ttw__pos

    def ttw__back(self: inout[Self], n: int) -> None:
        self.ttw__pos -= n

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        self.ttw__check("seek of closed file")
        if whence < 0 or whence > 2:
            raise ValueError(f"whence value {whence} unsupported")
        self.flush()
        to = offset
        if whence == 1:
            to += self.ttw__pos
        elif whence == 2:
            to += ttw__native_fs_fd_size(self.ttw__fd)
        if to < 0:
            ttw__native_fs_refuse(22, "Invalid argument")
        self.ttw__ahead = b""
        self.ttw__pos = to
        self.ttw__start = to
        return to

    def truncate(self: inout[Self], size: int | None = None) -> int:
        self.ttw__check("truncate of closed file")
        if not self.ttw__writes:
            raise UnsupportedOperation("truncate")
        self.flush()
        cut = self.ttw__pos if size is None else size
        if cut < 0:
            ttw__native_fs_refuse(22, "Invalid argument")
        self.ttw__ahead = b""
        ttw__native_fs_fd_truncate(self.ttw__fd, cut)
        return cut


def character_bytes(first: int) -> int:
    if first < 0xC0:
        return 1
    if first < 0xE0:
        return 2
    return 3 if first < 0xF0 else 4


def without_returns(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n") if "\r" in text else text


class TextFile(Generic[N]):
    def __init__(self, raw: own[BytesFile[N]], newline: str | None) -> None:
        self.ttw__raw: BytesFile[N] = raw
        self.ttw__newline: str | None = newline
        self.ttw__looping: bool = False
        self.ttw__from: int = -1

    @property
    def name(self) -> N:
        return self.ttw__raw.name

    @property
    def closed(self) -> bool:
        return self.ttw__raw.ttw__shut

    def close(self: inout[Self]) -> None:
        self.ttw__raw.close()

    def __enter__(self) -> Self:
        self.ttw__raw.ttw__check(CLOSED)
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.ttw__raw.close()

    def readable(self) -> bool:
        return self.ttw__raw.readable()

    def writable(self) -> bool:
        return self.ttw__raw.writable()

    def seekable(self) -> bool:
        return self.ttw__raw.seekable()

    def isatty(self) -> bool:
        return self.ttw__raw.isatty()

    def fileno(self) -> int:
        return self.ttw__raw.fileno()

    def flush(self: inout[Self]) -> None:
        self.ttw__raw.ttw__check(CLOSED)
        self.ttw__looping = False
        self.ttw__raw.flush()

    def write(self: inout[Self], s: str) -> int:
        self.ttw__raw.ttw__check(CLOSED)
        if not self.ttw__raw.ttw__writes:
            raise UnsupportedOperation("not writable")
        if self.ttw__from >= 0:
            spot = self.ttw__spot()
            self.ttw__raw.seek(spot)
            self.ttw__from = -1
        self.ttw__raw.write(s.encode())
        return len(s)

    def writelines(self: inout[Self], lines: list[str]) -> None:
        self.ttw__raw.ttw__check(CLOSED)
        for line in lines:
            self.write(line)

    def ttw__spot(self) -> int:
        at = self.ttw__raw.ttw__pos
        if self.ttw__from < 0 or at == self.ttw__from:
            return at
        size = ttw__native_fs_fd_size(self.ttw__raw.ttw__fd)
        if at < size and size - self.ttw__from > BLOCK:
            raise OSError(SEEK_FIRST)
        return size

    def ttw__reading(self: inout[Self]) -> None:
        self.ttw__raw.ttw__check(CLOSED)
        if not self.ttw__raw.ttw__reads:
            raise UnsupportedOperation("not readable")
        if self.ttw__from < 0:
            self.ttw__from = self.ttw__raw.ttw__pos

    def ttw__shown(self, data: bytes) -> str:
        return without_returns(data.decode()) if self.ttw__newline is None else data.decode()

    def ttw__span(self: inout[Self], size: int) -> int:
        at = self.ttw__raw.ttw__look(min(size, self.ttw__raw.ttw__left()) * 4 + 1)
        end = len(self.ttw__raw.ttw__ahead)
        i = at
        taken = 0
        while taken < size and i < end:
            first = self.ttw__raw.ttw__ahead[i]
            pair = first == 13 and self.ttw__newline is None and self.ttw__raw.ttw__ahead[i + 1 : i + 2] == b"\n"
            i += 2 if pair else character_bytes(first)
            taken += 1
        return min(i, end) - at

    def read(self: inout[Self], size: int | None = None) -> str:
        self.ttw__reading()
        if size is None or size < 0:
            return self.ttw__shown(self.ttw__raw.read())
        return self.ttw__shown(self.ttw__raw.read(self.ttw__span(size)))

    def ttw__whole_line(self: inout[Self]) -> bytes:
        data = self.ttw__raw.readline()
        cut = -1 if self.ttw__newline == "\n" else data.find(b"\r")
        if cut < 0:
            return data
        end = cut + 2 if data[cut + 1 : cut + 2] == b"\n" else cut + 1
        self.ttw__raw.ttw__back(len(data) - end)
        return data[:end]

    def readline(self: inout[Self], size: int | None = None) -> str:
        self.ttw__reading()
        data = self.ttw__whole_line()
        line = self.ttw__shown(data)
        if size is None or size < 0 or len(line) <= size:
            return line
        self.ttw__raw.ttw__back(len(data) - len(line[:size].encode()))
        return line[:size]

    def readlines(self: inout[Self]) -> list[str]:
        out: list[str] = []
        line = self.readline()
        while line != "":
            out.append(line)
            line = self.readline()
        return out

    def __iter__(self: inout[Self]) -> Iterator[str]:
        self.ttw__looping = True
        line = self.readline()
        while line != "":
            yield line
            line = self.readline()
        self.ttw__looping = False

    def tell(self: inout[Self]) -> int:
        self.ttw__raw.ttw__check(CLOSED)
        if self.ttw__looping:
            raise OSError("telling position disabled by next() call")
        return self.ttw__raw.ttw__pos

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        self.ttw__raw.ttw__check(CLOSED)
        if whence < 0 or whence > 2:
            raise ValueError(f"invalid whence ({whence}, should be 0, 1 or 2)")
        if whence == 1 and offset != 0:
            raise UnsupportedOperation("can't do nonzero cur-relative seeks")
        if whence == 2 and offset != 0:
            raise UnsupportedOperation("can't do nonzero end-relative seeks")
        if whence == 0 and offset < 0:
            raise ValueError(f"negative seek position {offset}")
        self.flush()
        self.ttw__from = -1
        return self.ttw__raw.seek(offset, whence)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        self.flush()
        cut = self.ttw__spot() if size is None else size
        return self.ttw__raw.truncate(cut)


def opened(suffix: str | None, prefix: str | None, dir: str | None) -> tuple[int, str]:
    base = gettempdir() if dir is None else absolute(dir)
    for _ in range(100):
        path = random_path(suffix, prefix, base)
        fd = -1
        try:
            fd = ttw__native_fs_fd_create(path)
        except FileExistsError:
            pass
        if fd >= 0:
            return fd, path
    ttw__native_fs_refuse(17, "No usable temporary file name found")


def mkstemp(
    suffix: str | None = None, prefix: str | None = None, dir: str | None = None, text: bool = False
) -> tuple[int, str]:
    return opened(suffix, prefix, dir)


def named(mode: str, suffix: str | None, prefix: str | None, dir: str | None, delete: bool) -> BytesFile[str]:
    fd, path = opened(suffix, prefix, dir)
    return BytesFile[str](fd, path, path if delete else "", mode)


def unnamed(mode: str, suffix: str | None, prefix: str | None, dir: str | None) -> BytesFile[int]:
    fd, path = opened(suffix, prefix, dir)
    ttw__native_fs_unlink(path)
    return BytesFile[int](fd, fd, "", mode)


def NamedTemporaryFile(
    mode: str = "w+b",
    buffering: int = -1,
    encoding: str | None = None,
    newline: str | None = None,
    suffix: str | None = None,
    prefix: str | None = None,
    dir: str | None = None,
    delete: bool = True,
    *,
    errors: str | None = None,
) -> BytesFile[str]:
    return named(mode, suffix, prefix, dir, delete)


def NamedTemporaryFile_text(
    mode: str = "w+b",
    buffering: int = -1,
    encoding: str | None = None,
    newline: str | None = None,
    suffix: str | None = None,
    prefix: str | None = None,
    dir: str | None = None,
    delete: bool = True,
    *,
    errors: str | None = None,
) -> TextFile[str]:
    return TextFile[str](named(mode, suffix, prefix, dir, delete), newline)


def TemporaryFile(
    mode: str = "w+b",
    buffering: int = -1,
    encoding: str | None = None,
    newline: str | None = None,
    suffix: str | None = None,
    prefix: str | None = None,
    dir: str | None = None,
    *,
    errors: str | None = None,
) -> BytesFile[int]:
    return unnamed(mode, suffix, prefix, dir)


def TemporaryFile_text(
    mode: str = "w+b",
    buffering: int = -1,
    encoding: str | None = None,
    newline: str | None = None,
    suffix: str | None = None,
    prefix: str | None = None,
    dir: str | None = None,
    *,
    errors: str | None = None,
) -> TextFile[int]:
    return TextFile[int](unnamed(mode, suffix, prefix, dir), newline)


__all__ = [
    "NamedTemporaryFile",
    "TemporaryDirectory",
    "TemporaryFile",
    "gettempdir",
    "gettempprefix",
    "mkdtemp",
    "mkstemp",
]
