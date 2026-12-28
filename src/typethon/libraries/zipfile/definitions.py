from __future__ import annotations

from collections.abc import Iterator
from typing import Self

from typethon import borrow, inout, own
from typethon.libraries.zipfile.parts.definitions import (
    BLOCK,
    END_MARK,
    ENTRY_MARK,
    FILE_MARK,
    LIMIT,
    LOCATOR_MARK,
    MOST,
    PYTHON,
    TOP,
    UTF8_NAME,
    WIDE_MARK,
    ZIP_BZIP2,
    ZIP_DEFLATED,
    ZIP_LZMA,
    ZIP_STORED,
    BadZipFile,
    BadZipfile,
    LargeZipFile,
    check_method,
    dos_date,
    dos_time,
    entry_name,
    error,
    local_time,
    make_folders,
    method_name,
    normal,
    number,
    old_bytes,
    packed,
    permissions,
    squeezed,
    until_null,
    wide_field,
    wide_number,
    without_wide,
    writing_time,
    zlib_error,
)


class ZipInfo:
    def __init__(
        self,
        filename: str = "NoName",
        date_time: tuple[int, int, int, int, int, int] = (1980, 1, 1, 0, 0, 0),
    ) -> None:
        if date_time[0] < 1980:
            raise ValueError("ZIP does not support timestamps before 1980")
        self.orig_filename: str = filename
        self.filename: str = until_null(filename)
        self.date_time: tuple[int, int, int, int, int, int] = date_time
        self.compress_type: int = ZIP_STORED
        self.ttw__compress_level: int | None = None
        self.comment: bytes = b""
        self.extra: bytes = b""
        self.create_system: int = 3
        self.create_version: int = 20
        self.extract_version: int = 20
        self.reserved: int = 0
        self.flag_bits: int = 0
        self.volume: int = 0
        self.internal_attr: int = 0
        self.external_attr: int = 0
        self.header_offset: int = 0
        self.CRC: int = 0
        self.compress_size: int = 0
        self.file_size: int = 0
        self.ttw__end_offset: int = -1

    def is_dir(self) -> bool:
        return self.filename.endswith("/")

    def __repr__(self) -> str:
        out: list[str] = [f"<ZipInfo filename={self.filename!r}"]
        if self.compress_type != ZIP_STORED:
            out.append(f" compress_type={method_name(self.compress_type)}")
        high = self.external_attr >> 16
        low = self.external_attr & MOST
        if high != 0:
            out.append(f" filemode={permissions(high)!r}")
        if low != 0:
            out.append(f" external_attr={low:#x}")
        if not self.is_dir() or self.file_size != 0:
            out.append(f" file_size={self.file_size}")
        differs = self.compress_type != ZIP_STORED or self.file_size != self.compress_size
        if (not self.is_dir() or self.compress_size != 0) and differs:
            out.append(f" compress_size={self.compress_size}")
        out.append(">")
        return "".join(out)

    def ttw__stored_name(self) -> tuple[bytes, int]:
        plain = self.flag_bits & ~UTF8_NAME
        if self.filename.isascii():
            return self.filename.encode("ascii"), plain if PYTHON >= 313 else self.flag_bits
        if PYTHON >= 313 and plain == self.flag_bits:
            old = old_bytes(self.filename)
            if old is not None:
                return old, plain
        return self.filename.encode("utf-8"), plain | UTF8_NAME

    def FileHeader(self: inout[Self], zip64: bool | None = None) -> bytes:
        described = self.flag_bits & 8 == 0
        checked = self.CRC if described else 0
        size = self.file_size if described else 0
        shrunk = self.compress_size if described else 0
        extra = self.extra
        wide = size > LIMIT or shrunk > LIMIT
        if zip64 is not None:
            wide = zip64
        if wide:
            extra = extra + packed([(1, 2), (16, 2), (size, 8), (shrunk, 8)])
            size = TOP
            shrunk = TOP
            self.extract_version = max(45, self.extract_version)
            self.create_version = max(45, self.create_version)
        name, flags = self.ttw__stored_name()
        head = packed([(self.extract_version, 1), (self.reserved, 1), (flags, 2), (self.compress_type, 2)])
        stamp = packed([(dos_time(self.date_time), 2), (dos_date(self.date_time), 2)])
        sizes = packed([(checked, 4), (shrunk, 4), (size, 4), (len(name), 2), (len(extra), 2)])
        return FILE_MARK + head + stamp + sizes + name + extra

    def ttw__decode_extra(self: inout[Self], name_check: int) -> None:
        at = 0
        while at + 4 <= len(self.extra):
            kind = number(self.extra, at, 2)
            size = number(self.extra, at + 2, 2)
            if at + 4 + size > len(self.extra):
                raise BadZipFile(f"Corrupt extra field {kind:04x} (size={size})")
            field = self.extra[at + 4 : at + 4 + size]
            if kind == 1:
                self.ttw__take_wide(field)
            elif kind == 0x7075 and PYTHON >= 312:
                self.ttw__take_name(field, name_check)
            at += 4 + size

    def ttw__take_wide(self: inout[Self], field: bytes) -> None:
        at = 0
        if self.file_size == TOP:
            self.file_size = wide_field(field, at, "File size")
            at += 8
        if self.compress_size == TOP:
            self.compress_size = wide_field(field, at, "Compress size")
            at += 8
        if self.header_offset == TOP:
            self.header_offset = wide_field(field, at, "Header offset")

    def ttw__take_name(self: inout[Self], field: bytes, name_check: int) -> None:
        if len(field) < 5:
            raise BadZipFile("Corrupt unicode path extra field (0x7075)")
        if field[0] != 1 or number(field, 1, 4) != name_check:
            return
        try:
            name = field[5:].decode("utf-8")
        except UnicodeDecodeError as e:
            raise BadZipFile("Corrupt unicode path extra field (0x7075): invalid utf-8 bytes") from e
        if name != "":
            self.filename = until_null(name)


def ZipInfo__from_file(filename: str, arcname: str | None = None, *, strict_timestamps: bool = True) -> ZipInfo:
    ttw__native_fs_stat(filename, True)
    mode = ttw__native_fs_stat_part(0) & MOST
    size = ttw__native_fs_stat_part(6)
    stamp = local_time(ttw__native_fs_stat_part(9))
    if not strict_timestamps and stamp[0] < 1980:
        stamp = (1980, 1, 1, 0, 0, 0)
    elif not strict_timestamps and stamp[0] > 2107:
        stamp = (2107, 12, 31, 23, 59, 59)
    name = normal(filename if arcname is None else arcname).lstrip("/")
    if name == "":
        raise IndexError("string index out of range")
    folder = mode >> 12 == 4
    info = ZipInfo(name + "/" if folder else name, stamp)
    info.external_attr = mode << 16
    if folder:
        info.external_attr |= 0x10
    else:
        info.file_size = size
    return info


def directory_info(data: bytes, at: int, before: int) -> ZipInfo:
    flags = number(data, at + 8, 2)
    name_end = at + 46 + number(data, at + 28, 2)
    extra_end = name_end + number(data, at + 30, 2)
    raw_name = data[at + 46 : name_end]
    info = ZipInfo(entry_name(raw_name, flags))
    info.extra = data[name_end:extra_end]
    info.comment = data[extra_end : extra_end + number(data, at + 32, 2)]
    info.create_version = number(data, at + 4, 1)
    info.create_system = number(data, at + 5, 1)
    info.extract_version = number(data, at + 6, 1)
    info.reserved = number(data, at + 7, 1)
    if info.extract_version > 63:
        raise NotImplementedError(f"zip file version {info.extract_version / 10:.1f}")
    info.flag_bits = flags
    info.compress_type = number(data, at + 10, 2)
    clock = number(data, at + 12, 2)
    day = number(data, at + 14, 2)
    info.date_time = (
        (day >> 9) + 1980,
        (day >> 5) & 15,
        day & 31,
        clock >> 11,
        (clock >> 5) & 63,
        (clock & 31) * 2,
    )
    info.CRC = number(data, at + 16, 4)
    info.compress_size = number(data, at + 20, 4)
    info.file_size = number(data, at + 24, 4)
    info.volume = number(data, at + 34, 2)
    info.internal_attr = number(data, at + 36, 2)
    info.external_attr = number(data, at + 38, 4)
    info.header_offset = number(data, at + 42, 4)
    info.ttw__decode_extra(ttw__native_fs_zlib_crc32(raw_name, 0))
    info.header_offset += before
    return info


def directory_entry(info: ZipInfo) -> bytes:
    size = info.file_size
    shrunk = info.compress_size
    offset = info.header_offset
    extra = info.extra
    least = 0
    wide: list[tuple[int, int]] = []
    if size > LIMIT or shrunk > LIMIT:
        wide.append((size, 8))
        wide.append((shrunk, 8))
        size = TOP
        shrunk = TOP
    if offset > LIMIT:
        wide.append((offset, 8))
        offset = TOP
    if len(wide) > 0:
        extra = packed([(1, 2), (8 * len(wide), 2)]) + packed(wide) + without_wide(extra)
        least = 45
    name, flags = info.ttw__stored_name()
    made = packed([(max(least, info.create_version), 1), (info.create_system, 1)])
    head = packed([(max(least, info.extract_version), 1), (info.reserved, 1), (flags, 2), (info.compress_type, 2)])
    stamp = packed([(dos_time(info.date_time), 2), (dos_date(info.date_time), 2)])
    sizes = packed([(info.CRC, 4), (shrunk, 4), (size, 4), (len(name), 2), (len(extra), 2), (len(info.comment), 2)])
    places = packed([(0, 2), (info.internal_attr, 2), (info.external_attr, 4), (offset, 4)])
    return ENTRY_MARK + made + head + stamp + sizes + places + name + extra + info.comment


class EndRecord:
    def __init__(self, data: bytes, at: int) -> None:
        self.at: int = at
        self.disk: int = number(data, at + 4, 2)
        self.first_disk: int = number(data, at + 6, 2)
        self.entries: int = number(data, at + 10, 2)
        self.size: int = number(data, at + 12, 4)
        self.offset: int = number(data, at + 16, 4)
        self.comment: bytes = data[at + 22 : at + 22 + number(data, at + 20, 2)]

    def widen(self: inout[Self], data: bytes) -> None:
        locator = self.at - 20
        if locator < 0 or data[locator : locator + 4] != LOCATOR_MARK:
            return
        if number(data, locator + 4, 4) != 0 or number(data, locator + 16, 4) > 1:
            raise BadZipFile("zipfiles that span multiple disks are not supported")
        given = wide_number(data, locator + 8)
        if given > locator - 56:
            raise BadZipFile("Corrupt zip64 end of central directory locator")
        self.take_wide(data, given, locator - 56)

    def take_wide(self: inout[Self], data: bytes, given: int, expected: int) -> None:
        at = given
        if data[at : at + 4] != WIDE_MARK:
            at = expected
        if data[at : at + 4] != WIDE_MARK:
            raise BadZipFile("Zip64 end of central directory record not found")
        size = wide_number(data, at + 40)
        offset = wide_number(data, at + 48)
        if offset + size != given or wide_number(data, at + 4) != 44 + expected - at:
            raise BadZipFile("Corrupt zip64 end of central directory record")
        self.disk = number(data, at + 16, 4)
        self.first_disk = number(data, at + 20, 4)
        self.entries = wide_number(data, at + 32)
        self.size = size
        self.offset = offset
        self.at = at


def end_record(data: bytes) -> EndRecord | None:
    at = len(data) - 22
    if at < 0:
        return None
    if data[at : at + 4] != END_MARK or data[at + 20 :] != b"\x00\x00":
        at = data.rfind(END_MARK, max(at - (MOST if PYTHON >= 312 else MOST + 1), 0))
    if at < 0 or at + 22 > len(data):
        return None
    found = EndRecord(data, at)
    found.widen(data)
    return found


def holds_archive(data: bytes) -> bool:
    found = end_record(data)
    if found is None:
        return False
    if PYTHON < 314 or (found.entries == 0 and found.size == 0 and found.offset == 0):
        return True
    at = found.at - found.size
    whole = found.disk == found.first_disk and found.size >= 46 and at >= 0
    return whole and at + 46 <= len(data) and data[at : at + 4] == ENTRY_MARK


def is_zipfile(filename: str) -> bool:
    try:
        return holds_archive(ttw__native_fs_read_bytes(filename))
    except (OSError, BadZipFile):
        return False


def is_zipfile__of_buffer(filename: inout[_io_BinaryIO]) -> bool:
    before = filename.tell()
    filename.seek(0)
    data = filename.read()
    filename.seek(before)
    try:
        return holds_archive(data)
    except BadZipFile:
        return False


class ZipExtFile:
    def __init__(self, *, ttw__raw: bytes, ttw__info: ZipInfo) -> None:
        self.name: str = ttw__info.filename
        self.mode: str = "rb" if PYTHON >= 313 else "r"
        self.ttw__raw: bytes = ttw__raw
        self.ttw__kind: int = ttw__info.compress_type
        self.ttw__size: int = ttw__info.file_size
        self.ttw__check: int = ttw__info.CRC
        self.ttw__short: bool = len(ttw__raw) < ttw__info.compress_size
        self.ttw__body: bytes = b""
        self.ttw__whole: bool = False
        self.ttw__checking: bool = True
        self.ttw__at: int = 0
        self.ttw__shut: bool = False

    @property
    def closed(self) -> bool:
        return self.ttw__shut

    def __repr__(self) -> str:
        if self.ttw__shut:
            return "<zipfile.ZipExtFile [closed]>"
        mode = "" if PYTHON >= 313 else f" mode={self.mode!r}"
        kind = "" if self.ttw__kind == ZIP_STORED else f" compress_type={method_name(self.ttw__kind)}"
        return f"<zipfile.ZipExtFile name={self.name!r}{mode}{kind}>"

    def ttw__load(self: inout[Self], wanted: int) -> None:
        if self.ttw__whole or wanted <= len(self.ttw__body):
            return
        most = min(max(wanted, BLOCK, 2 * len(self.ttw__body)), self.ttw__size)
        status = 0
        if self.ttw__kind == ZIP_DEFLATED:
            self.ttw__body = ttw__native_fs_zlib_inflate(self.ttw__raw, 0, -15, most)
            status = ttw__native_fs_zlib_status()
        else:
            self.ttw__body = self.ttw__raw[: self.ttw__size]
        if len(self.ttw__body) == most and most < self.ttw__size:
            return
        if status != 0 and status != -5:
            if wanted <= len(self.ttw__body):
                return
            raise zlib_error(f"Error {status} while decompressing data: {ttw__native_fs_zlib_message()}")
        if self.ttw__short and len(self.ttw__body) < self.ttw__size:
            raise EOFError
        self.ttw__raw = b""
        self.ttw__whole = True

    def ttw__taken(self: inout[Self], end: int) -> bytes:
        if self.ttw__checking and self.ttw__whole and max(end, self.ttw__at + BLOCK) >= len(self.ttw__body):
            self.ttw__checking = False
            if ttw__native_fs_zlib_crc32(self.ttw__body, 0) != self.ttw__check:
                raise BadZipFile(f"Bad CRC-32 for file {self.name!r}")
        start = self.ttw__at
        self.ttw__at = end
        return self.ttw__body[start:end]

    def read(self: inout[Self], n: int | None = -1) -> bytes:
        if self.ttw__shut:
            raise ValueError("read from closed file.")
        if n == 0:
            return b""
        size = self.ttw__size if n is None or n < 0 else min(n, self.ttw__size)
        self.ttw__load(min(self.ttw__at + max(size, BLOCK), self.ttw__size))
        return self.ttw__taken(min(self.ttw__at + size, len(self.ttw__body)))

    def readline(self: inout[Self], limit: int = -1) -> bytes:
        if self.ttw__shut:
            raise ValueError("read from closed file.")
        self.ttw__load(min(self.ttw__at + BLOCK, self.ttw__size))
        end = self.ttw__body.find(b"\n", self.ttw__at) + 1
        while end == 0 and not self.ttw__whole:
            self.ttw__load(len(self.ttw__body) + 1)
            end = self.ttw__body.find(b"\n", self.ttw__at) + 1
        if end == 0:
            end = len(self.ttw__body)
        if limit >= 0:
            end = min(end, self.ttw__at + limit)
        return self.ttw__taken(end)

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

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        if self.ttw__shut:
            raise ValueError("seek on closed file.")
        if whence < 0 or whence > 2:
            raise ValueError("whence must be os.SEEK_SET (0), os.SEEK_CUR (1), or os.SEEK_END (2)")
        base = 0 if whence == 0 else self.ttw__at if whence == 1 else self.ttw__size
        target = max(min(base + offset, self.ttw__size), 0)
        if target != self.ttw__at:
            self.ttw__move(target)
        return self.ttw__at

    def ttw__move(self: inout[Self], target: int) -> None:
        if self.ttw__kind == ZIP_STORED:
            self.ttw__checking = False
        self.ttw__load(target)
        if target > self.ttw__at:
            self.ttw__taken(min(target, len(self.ttw__body)))
        else:
            self.ttw__at = target

    def tell(self) -> int:
        if self.ttw__shut:
            raise ValueError("tell on closed file.")
        return self.ttw__at

    def readable(self) -> bool:
        if self.ttw__shut:
            raise ValueError("I/O operation on closed file.")
        return True

    def seekable(self) -> bool:
        if self.ttw__shut:
            raise ValueError("I/O operation on closed file.")
        return True

    def writable(self) -> bool:
        return False

    def close(self: inout[Self]) -> None:
        self.ttw__shut = True

    def __enter__(self) -> Self:
        if self.ttw__shut:
            raise ValueError("I/O operation on closed file.")
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.close()


def first_bytes(path: str, mode: str) -> bytes:
    if mode == "x":
        ttw__native_fs_touch(path, False, 0o666)
        return b""
    if mode == "w" or (mode == "a" and ttw__native_fs_kind(path, True) == 0):
        ttw__native_fs_write_bytes(path, b"")
        return b""
    return ttw__native_fs_read_bytes(path)


def check_reading(mode: str) -> None:
    if mode not in ("r", "w"):
        raise ValueError('open() requires mode "r" or "w"')
    if mode == "w":
        raise NotImplementedError('typethon opens a member with mode "r"; add one with `write` or `writestr`')


def check_flags(flags: int) -> None:
    if flags & 0x20 != 0:
        raise NotImplementedError("compressed patched data (flag bit 5)")
    if flags & 0x40 != 0:
        raise NotImplementedError("strong encryption (flag bit 6)")


class ZipFile:
    def __init__(
        self,
        file: str | None,
        mode: str = "r",
        compression: int = ZIP_STORED,
        allowZip64: bool = True,
        compresslevel: int | None = None,
        *,
        strict_timestamps: bool = True,
    ) -> None:
        if mode not in ("r", "w", "x", "a"):
            raise ValueError("ZipFile requires mode 'r', 'w', 'x', or 'a'")
        check_method(compression)
        self.filename: str | None = file
        self.mode: str = mode
        self.compression: int = compression
        self.compresslevel: int | None = compresslevel
        self.ttw__allowZip64: bool = allowZip64
        self.ttw__strict: bool = strict_timestamps
        self.filelist: list[ZipInfo] = []
        self.ttw__index: dict[str, int] = {}
        self.ttw__data: bytes = b""
        self.ttw__tail: list[bytes] = []
        self.ttw__written: dict[int, int] = {}
        self.start_dir: int = 0
        self.ttw__kept: int = 0
        self.ttw__remark: bytes = b""
        self.ttw__modified: bool = False
        self.ttw__shut: bool = False
        if file is not None:
            self.ttw__take(first_bytes(file, mode), 0)

    def ttw__take(self: inout[Self], data: bytes, at: int) -> None:
        self.ttw__data = data
        self.start_dir = at
        self.ttw__modified = self.mode == "w" or self.mode == "x"
        if self.mode == "r":
            self.ttw__read_directory()
        elif self.mode == "a":
            try:
                self.ttw__read_directory()
            except BadZipFile:
                self.start_dir = len(self.ttw__data)
                self.ttw__modified = True
        self.ttw__kept = self.start_dir

    def ttw__read_directory(self: inout[Self]) -> None:
        found = end_record(self.ttw__data)
        if found is None:
            raise BadZipFile("File is not a zip file")
        self.ttw__remark = found.comment
        self.start_dir = found.at - found.size
        if self.start_dir < 0:
            raise BadZipFile("Bad offset for central directory")
        listed = self.ttw__data[self.start_dir : found.at]
        at = 0
        while at < len(listed):
            if at + 46 > len(listed):
                raise BadZipFile("Truncated central directory")
            if listed[at : at + 4] != ENTRY_MARK:
                raise BadZipFile("Bad magic number for central directory")
            info = directory_info(listed, at, self.start_dir - found.offset)
            at += 46 + number(listed, at + 28, 2) + number(listed, at + 30, 2) + number(listed, at + 32, 2)
            self.ttw__index[info.filename] = len(self.filelist)
            self.filelist.append(info)
        self.ttw__mark_ends()

    def ttw__mark_ends(self: inout[Self]) -> None:
        offsets = [info.header_offset for info in self.filelist]
        order = sorted(range(len(offsets)), key=lambda i: offsets[i], reverse=True)
        end = self.start_dir
        for i in order:
            self.filelist[i].ttw__end_offset = end
            end = offsets[i]

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def __repr__(self) -> str:
        if self.ttw__shut:
            return "<zipfile.ZipFile [closed]>"
        name = self.filename
        shown = "" if name is None else f" filename={name!r}"
        return f"<zipfile.ZipFile{shown} mode={self.mode!r}>"

    @property
    def comment(self) -> bytes:
        return self.ttw__remark

    @comment.setter
    def comment(self: inout[Self], comment: bytes) -> None:
        self.ttw__remark = comment[:MOST]
        self.ttw__modified = True

    def namelist(self) -> list[str]:
        return [info.filename for info in self.filelist]

    def infolist(self) -> borrow[list[ZipInfo]]:
        return self.filelist

    def getinfo(self, name: str) -> borrow[ZipInfo]:
        if name not in self.ttw__index:
            raise KeyError(f"There is no item named {name!r} in the archive")
        return self.filelist[self.ttw__index[name]]

    def printdir(self) -> None:
        print(f"{'File Name':<46} {'Modified    ':>19} {'Size':>12}")
        for info in self.filelist:
            year, month, day, hour, minute, second = info.date_time
            date = f"{year}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}"
            print(f"{info.filename:<46} {date} {info.file_size:>12}")

    def testzip(self) -> str | None:
        for name in self.namelist():
            try:
                self.read(name)
            except BadZipFile:
                return name
        return None

    def ttw__check_open(self) -> None:
        if self.ttw__shut:
            raise ValueError("Attempt to use ZIP archive that was already closed")

    def ttw__check_writable(self) -> None:
        if self.ttw__shut:
            raise ValueError("Attempt to write to ZIP archive that was already closed")

    def ttw__piece(self, header: int, at: int, size: int) -> bytes:
        if header in self.ttw__written:
            return self.ttw__tail[self.ttw__written[header]][at : at + size]
        if header < 0:
            if self.filename is not None:
                ttw__native_fs_refuse(22, "Invalid argument")
            raise ValueError(f"negative seek value {header}")
        start = header + at
        return self.ttw__data[start : start + size]

    def ttw__opened(self, info: ZipInfo, shown: str, pwd: bytes | None) -> ZipExtFile:
        self.ttw__check_open()
        head = self.ttw__piece(info.header_offset, 0, 30)
        if len(head) != 30:
            raise BadZipFile("Truncated file header")
        if head[:4] != FILE_MARK:
            raise BadZipFile("Bad magic number for file header")
        name = self.ttw__piece(info.header_offset, 30, number(head, 26, 2))
        check_flags(info.flag_bits)
        if entry_name(name, number(head, 6, 2)) != info.orig_filename:
            raise BadZipFile(f"File name in directory {info.orig_filename!r} and header {name!r} differ.")
        start = 30 + number(head, 26, 2) + number(head, 28, 2)
        reached = info.header_offset + start + info.compress_size
        allowed = info.ttw__end_offset < 0 or (info.ttw__end_offset == info.header_offset and PYTHON >= 312)
        if not allowed and reached > info.ttw__end_offset:
            raise BadZipFile(f"Overlapped entries: {info.orig_filename!r} (possible zip bomb)")
        if info.flag_bits & 1 != 0:
            if pwd is None or len(pwd) == 0:
                raise RuntimeError(f"File {shown} is encrypted, password required for extraction")
            raise NotImplementedError("typethon does not decrypt the files of an archive")
        check_method(info.compress_type)
        return ZipExtFile(ttw__raw=self.ttw__piece(info.header_offset, start, info.compress_size), ttw__info=info)

    def read(self, name: str, pwd: bytes | None = None) -> bytes:
        self.ttw__check_open()
        held = self.ttw__opened(self.getinfo(name), f"{name!r}", pwd)
        return held.read()

    def ttw__read_info(self, name: ZipInfo, pwd: bytes | None = None) -> bytes:
        held = self.ttw__opened(name, f"{name!r}", pwd)
        return held.read()

    def open(self, name: str, mode: str = "r", pwd: bytes | None = None) -> ZipExtFile:
        return ZipFile__member(self, name, mode, pwd)

    def ttw__open_info(self, name: ZipInfo, mode: str = "r", pwd: bytes | None = None) -> ZipExtFile:
        return ZipFile__member_info(self, name, mode, pwd)

    def extract(self, member: str, path: str | None = None, pwd: bytes | None = None) -> str:
        return self.ttw__extract_info(self.getinfo(member), path, pwd)

    def ttw__extract_info(self, member: ZipInfo, path: str | None = None, pwd: bytes | None = None) -> str:
        root = ttw__native_fs_getcwd() if path is None else path
        inner = "/".join([part for part in member.filename.split("/") if part not in ("", ".", "..")])
        if inner == "" and not member.is_dir() and PYTHON >= 312:
            raise ValueError("Empty filename.")
        target = normal(root + inner if root == "" or root.endswith("/") else f"{root}/{inner}")
        make_folders(target.rpartition("/")[0])
        if member.is_dir():
            if ttw__native_fs_kind(target, True) != 2:
                ttw__native_fs_mkdir(target, 0o777)
            return target
        held = self.ttw__opened(member, f"{member!r}", pwd)
        data = b""
        try:
            data = held.read()
        finally:
            ttw__native_fs_write_bytes(target, data)
        return target

    def extractall(self, path: str | None = None, members: list[str] | None = None, pwd: bytes | None = None) -> None:
        for name in self.namelist() if members is None else members:
            self.extract(name, path, pwd)

    def ttw__check_write(self, info: ZipInfo) -> None:
        if self.mode == "r":
            raise ValueError("write() requires mode 'w', 'x', or 'a'")
        if self.ttw__shut:
            raise ValueError("Attempt to write ZIP archive that was already closed")
        check_method(info.compress_type)
        if self.ttw__allowZip64:
            return
        if len(self.filelist) >= MOST:
            raise LargeZipFile("Files count would require ZIP64 extensions")
        if info.file_size > LIMIT:
            raise LargeZipFile("Filesize would require ZIP64 extensions")
        if info.header_offset > LIMIT:
            raise LargeZipFile("Zipfile size would require ZIP64 extensions")

    def ttw__add(self: inout[Self], info: own[ZipInfo], content: bytes) -> None:
        info.flag_bits = UTF8_NAME if PYTHON >= 313 else 0
        if info.external_attr == 0:
            info.external_attr = 0o600 << 16
        wide = info.file_size * 1.05 > LIMIT
        if wide and not self.ttw__allowZip64:
            raise LargeZipFile("Filesize would require ZIP64 extensions")
        info.header_offset = self.start_dir
        self.ttw__check_write(info)
        body = squeezed(content, info.compress_type, info.ttw__compress_level)
        info.CRC = ttw__native_fs_zlib_crc32(content, 0)
        info.file_size = len(content)
        info.compress_size = len(body)
        head = info.FileHeader(wide)
        self.ttw__keep(info, head + body)

    def ttw__keep(self: inout[Self], info: own[ZipInfo], chunk: bytes) -> None:
        self.ttw__modified = True
        self.ttw__written[info.header_offset] = len(self.ttw__tail)
        self.ttw__index[info.filename] = len(self.filelist)
        self.start_dir += len(chunk)
        self.ttw__tail.append(chunk)
        self.filelist.append(info)

    def write(
        self: inout[Self],
        filename: str,
        arcname: str | None = None,
        compress_type: int | None = None,
        compresslevel: int | None = None,
    ) -> None:
        self.ttw__check_writable()
        info = ZipInfo__from_file(filename, arcname, strict_timestamps=self.ttw__strict)
        if info.is_dir():
            self.ttw__mkdir_info(info)
            return
        info.compress_type = self.compression if compress_type is None else compress_type
        info.ttw__compress_level = self.compresslevel if compresslevel is None else compresslevel
        self.ttw__add(info, ttw__native_fs_read_bytes(filename))

    def writestr(
        self: inout[Self],
        zinfo_or_arcname: str,
        data: str | bytes,
        compress_type: int | None = None,
        compresslevel: int | None = None,
    ) -> None:
        info = ZipInfo(zinfo_or_arcname, writing_time())
        if info.filename == "" and PYTHON < 312:
            raise IndexError("string index out of range")
        info.compress_type = self.compression
        info.ttw__compress_level = self.compresslevel
        info.external_attr = 0o40775 << 16 | 0x10 if info.is_dir() else 0o600 << 16
        self.ttw__writestr_info(info, data, compress_type, compresslevel)

    def ttw__writestr_info(
        self: inout[Self],
        zinfo_or_arcname: own[ZipInfo],
        data: str | bytes,
        compress_type: int | None = None,
        compresslevel: int | None = None,
    ) -> None:
        self.ttw__check_writable()
        content = data.encode("utf-8") if isinstance(data, str) else data
        if compress_type is not None:
            zinfo_or_arcname.compress_type = compress_type
        if compresslevel is not None:
            zinfo_or_arcname.ttw__compress_level = compresslevel
        zinfo_or_arcname.file_size = len(content)
        self.ttw__add(zinfo_or_arcname, content)

    def mkdir(self: inout[Self], zinfo_or_directory_name: str, mode: int = 511) -> None:
        name = zinfo_or_directory_name
        info = ZipInfo(name if name.endswith("/") else name + "/")
        info.external_attr = ((0o40000 | mode) & MOST) << 16 | 0x10
        self.ttw__mkdir_info(info)

    def ttw__mkdir_info(self: inout[Self], zinfo_or_directory_name: own[ZipInfo], mode: int = 511) -> None:
        if not zinfo_or_directory_name.is_dir():
            raise ValueError("The given ZipInfo does not describe a directory")
        zinfo_or_directory_name.header_offset = self.start_dir
        self.ttw__check_write(zinfo_or_directory_name)
        head = zinfo_or_directory_name.FileHeader(False)
        self.ttw__keep(zinfo_or_directory_name, head)

    def ttw__ending(self) -> bytes:
        entries = b"".join([directory_entry(info) for info in self.filelist])
        count = len(self.filelist)
        size = len(entries)
        offset = self.start_dir
        need = ""
        if count > MOST:
            need = "Files count"
        elif offset > LIMIT:
            need = "Central directory offset"
        elif size > LIMIT:
            need = "Central directory size"
        if need != "":
            if not self.ttw__allowZip64:
                raise LargeZipFile(f"{need} would require ZIP64 extensions")
            versions = packed([(44, 8), (45, 2), (45, 2), (0, 4), (0, 4)])
            places = packed([(count, 8), (count, 8), (size, 8), (offset, 8)])
            entries += WIDE_MARK + versions + places
            entries += LOCATOR_MARK + packed([(0, 4), (offset + size, 8), (1, 4)])
        counts = packed([(0, 4), (min(count, MOST), 2), (min(count, MOST), 2)])
        places = packed([(min(size, TOP), 4), (min(offset, TOP), 4), (len(self.ttw__remark), 2)])
        return entries + END_MARK + counts + places + self.ttw__remark

    def close(self: inout[Self]) -> None:
        if self.ttw__shut:
            return
        self.ttw__shut = True
        path = self.filename
        if path is not None and self.ttw__modified and self.mode != "r":
            ttw__native_fs_write_bytes(
                path, self.ttw__data[: self.ttw__kept] + b"".join(self.ttw__tail) + self.ttw__ending()
            )


def ZipFile__member(z: ZipFile, name: str, mode: str = "r", pwd: bytes | None = None) -> ZipExtFile:
    check_reading(mode)
    z.ttw__check_open()
    return z.ttw__opened(z.getinfo(name), f"{name!r}", pwd)


def ZipFile__member_info(z: ZipFile, name: ZipInfo, mode: str = "r", pwd: bytes | None = None) -> ZipExtFile:
    check_reading(mode)
    return z.ttw__opened(name, f"{name!r}", pwd)


def ZipFile__from_buffer(
    file: inout[_io_BinaryIO],
    mode: str = "r",
    compression: int = ZIP_STORED,
    allowZip64: bool = True,
    compresslevel: int | None = None,
    *,
    strict_timestamps: bool = True,
) -> ZipFile:
    made = ZipFile(None, mode, compression, allowZip64, compresslevel, strict_timestamps=strict_timestamps)
    if mode == "w" or mode == "x":
        made.ttw__take(b"", file.tell())
    else:
        file.seek(0)
        made.ttw__take(file.read(), 0)
    return made


def ZipFile__store_buffer(z: inout[ZipFile], file: inout[_io_BinaryIO]) -> None:
    z.close()
    if not z.ttw__modified or z.mode == "r":
        return
    file.seek(z.ttw__kept)
    file.write(b"".join(z.ttw__tail) + z.ttw__ending())
    if z.mode == "a":
        file.truncate()


__all__ = [
    "ZIP_BZIP2",
    "ZIP_DEFLATED",
    "ZIP_LZMA",
    "ZIP_STORED",
    "BadZipFile",
    "BadZipfile",
    "LargeZipFile",
    "ZipExtFile",
    "ZipFile",
    "ZipFile__from_buffer",
    "ZipFile__member",
    "ZipFile__store_buffer",
    "ZipInfo",
    "ZipInfo__from_file",
    "error",
    "is_zipfile",
    "is_zipfile__of_buffer",
]
