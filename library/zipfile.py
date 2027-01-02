from collections.abc import Iterable
from typing import Self

from _flows import Flow, crc32, packing, unpacking
from os import environ, fspath, getcwd, makedirs, mkdir, path, stat
from stat import filemode
from struct import pack
from time import gmtime, localtime, struct_time, time
from typethon import borrow, inout, own
from warnings import warn
from zlib import Z_FINISH, Z_NO_FLUSH, Z_SYNC_FLUSH

__all__ = [
    "BadZipFile",
    "BadZipfile",
    "LargeZipFile",
    "ZIP_BZIP2",
    "ZIP_DEFLATED",
    "ZIP_LZMA",
    "ZIP_STORED",
    "ZIP_ZSTANDARD",
    "ZipExtFile",
    "ZipFile",
    "ZipInfo",
    "error",
    "is_zipfile",
]

__lacks__ = {
    "Path": "extract the archive, or read its names with `namelist()`",
    "PyZipFile": "it compiles Python files, which a compiled program does not have",
}

ZIP_STORED = 0
ZIP_DEFLATED = 8
ZIP_BZIP2 = 12
ZIP_LZMA = 14
ZIP_ZSTANDARD = 93

LIMIT = 0x7FFFFFFF
MOST_FILES = 0xFFFF
TOP = 0xFFFFFFFF
NEWEST = 63
WIDE = 45
UTF8 = 0x800
LATER = 8
FILE_SIZE = 30
ENTRY_SIZE = 46
END_SIZE = 22
WIDE_END_SIZE = 56
LOCATOR_SIZE = 20
LEAST = 4096
BLOCK = 65536
OLD_PAGE = "ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜ¢£¥₧ƒáíóúñÑªº¿⌐¬½¼¡«»░▒▓│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╧╨╤╥╙╘╒╓╫╪┘┌█▄▌▐▀αßΓπΣσµτΦΘΩδ∞φε∩≡±≥≤⌠⌡÷≈°∙·√ⁿ²■\xa0"
METHODS = {
    0: "store",
    1: "shrink",
    2: "reduce",
    3: "reduce",
    4: "reduce",
    5: "reduce",
    6: "implode",
    7: "tokenize",
    8: "deflate",
    9: "deflate64",
    10: "implode",
    12: "bzip2",
    14: "lzma",
    18: "terse",
    19: "lz77",
    93: "zstd",
    97: "wavpack",
    98: "ppmd",
}

type Stamp = tuple[int, int, int, int, int, int]


class BadZipFile(Exception):
    pass


BadZipfile = BadZipFile
error = BadZipFile


class LargeZipFile(Exception):
    pass


def number(data: bytes, at: int, size: int) -> int:
    return int.from_bytes(data[at : at + size], "little")


def wide_number(data: bytes, at: int) -> int:
    return number(data, at, 4) + (min(number(data, at + 4, 4), 1 << 29) << 32)


def old_text(raw: bytes, encoding: str | None) -> str:
    if encoding is not None and encoding != "":
        return raw.decode(encoding)
    if raw.isascii():
        return raw.decode("ascii")
    return "".join([chr(byte) if byte < 128 else OLD_PAGE[byte - 128] for byte in raw])


def old_bytes(text: str) -> bytes | None:
    places = [ord(one) if ord(one) < 128 else 128 + OLD_PAGE.find(one) for one in text]
    if any(place == 127 and one != "\x7f" for place, one in zip(places, text)):
        return None
    return bytes_from(places, "bytes")


def until_null(name: str) -> str:
    return name.partition("\0")[0]


def method_name(kind: int) -> str:
    return METHODS.get(kind, str(kind))


def must_be_known(kind: int) -> None:
    if kind in (ZIP_BZIP2, ZIP_LZMA, ZIP_ZSTANDARD):
        raise NotImplementedError(f"typethon packs and unpacks ZIP_STORED and ZIP_DEFLATED, not {method_name(kind)}")
    if kind != ZIP_STORED and kind != ZIP_DEFLATED:
        raise NotImplementedError("That compression method is not supported")


def stamp_of(when: struct_time) -> Stamp:
    return (when.tm_year, when.tm_mon, when.tm_mday, when.tm_hour, when.tm_min, when.tm_sec)


def days_of(stamp: Stamp) -> int:
    return (stamp[0] - 1980) << 9 | stamp[1] << 5 | stamp[2]


def ticks_of(stamp: Stamp) -> int:
    return stamp[3] << 11 | stamp[4] << 5 | stamp[5] // 2


class Entry:
    def __init__(self, filename: str, date_time: Stamp) -> None:
        self.orig_filename: str = filename
        self.filename: str = until_null(filename)
        self.date_time: Stamp = date_time
        self.compress_type: int = ZIP_STORED
        self.compress_level: int | None = None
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
        self.ticks: int = 0
        self.stop: int = -1

    def stored_name(self) -> tuple[bytes, int]:
        plain = self.flag_bits & ~UTF8
        if self.filename.isascii():
            return self.filename.encode("ascii"), plain
        old = None if self.flag_bits & UTF8 != 0 else old_bytes(self.filename)
        if old is not None:
            return old, plain
        return self.filename.encode("utf-8"), plain | UTF8

    def read_extra(self: inout[Self], name_sum: int) -> None:
        at = 0
        while len(self.extra) - at >= 4:
            kind = number(self.extra, at, 2)
            size = number(self.extra, at + 2, 2)
            if size + 4 > len(self.extra) - at:
                raise BadZipFile(f"Corrupt extra field {kind:04x} (size={size})")
            field = self.extra[at + 4 : at + 4 + size]
            if kind == 1:
                self.read_wide(field)
            elif kind == 0x7075:
                self.read_name(field, name_sum)
            at += size + 4

    def read_wide(self: inout[Self], field: bytes) -> None:
        at = 0
        if self.file_size == TOP:
            self.file_size = wide_field(field, at, "File size")
            at += 8
        if self.compress_size == TOP:
            self.compress_size = wide_field(field, at, "Compress size")
            at += 8
        if self.header_offset == TOP:
            self.header_offset = wide_field(field, at, "Header offset")

    def read_name(self: inout[Self], field: bytes, name_sum: int) -> None:
        if len(field) < 5:
            raise BadZipFile("Corrupt unicode path extra field (0x7075)")
        if field[0] != 1 or number(field, 1, 4) != name_sum:
            return
        try:
            name = field[5:].decode("utf-8")
        except UnicodeDecodeError as wrong:
            raise BadZipFile("Corrupt unicode path extra field (0x7075): invalid utf-8 bytes") from wrong
        if name != "":
            self.filename = until_null(name)
        else:
            warn("Empty unicode path extra field (0x7075)", stacklevel=2)

    def header(self: inout[Self], zip64: bool | None) -> bytes:
        is_later = self.flag_bits & LATER != 0
        file_size = 0 if is_later else self.file_size
        compress_size = 0 if is_later else self.compress_size
        extra = self.extra
        is_wide = file_size > LIMIT or compress_size > LIMIT if zip64 is None else zip64
        if is_wide:
            extra += pack("<HHQQ", 1, 16, file_size, compress_size)
            file_size = TOP
            compress_size = TOP
            self.extract_version = max(WIDE, self.extract_version)
            self.create_version = max(WIDE, self.create_version)
        name, flags = self.stored_name()
        start = pack("<4s2B2H", b"PK\x03\x04", self.extract_version, self.reserved, flags, self.compress_type)
        times = pack("<2H", ticks_of(self.date_time), days_of(self.date_time))
        sizes = pack("<3L", 0 if is_later else self.CRC, compress_size, file_size)
        return start + times + sizes + pack("<2H", len(name), len(extra)) + name + extra

    def row(self) -> bytes:
        wide: list[int] = []
        file_size = self.file_size
        compress_size = self.compress_size
        offset = self.header_offset
        if file_size > LIMIT or compress_size > LIMIT:
            wide = [file_size, compress_size]
            file_size = TOP
            compress_size = TOP
        if offset > LIMIT:
            wide.append(offset)
            offset = TOP
        extra = self.extra
        least = 0
        if len(wide) > 0:
            extra = pack("<HH", 1, 8 * len(wide)) + b"".join([pack("<Q", one) for one in wide]) + without_wide(extra)
            least = WIDE
        name, flags = self.stored_name()
        made_by = max(least, self.create_version)
        needs = max(least, self.extract_version)
        start = pack("<4s4B2H", b"PK\x01\x02", made_by, self.create_system, needs, self.reserved, flags, self.compress_type)
        times = pack("<2H", ticks_of(self.date_time), days_of(self.date_time))
        sizes = pack("<3L3H", self.CRC, compress_size, file_size, len(name), len(extra), len(self.comment))
        places = pack("<2H2L", 0, self.internal_attr, self.external_attr, offset)
        return start + times + sizes + places + name + extra + self.comment


def wide_field(field: bytes, at: int, name: str) -> int:
    if len(field) < at + 8:
        raise BadZipFile(f"Corrupt zip64 extra field. {name} not found.")
    return wide_number(field, at)


def without_wide(extra: bytes) -> bytes:
    made = b""
    at = 0
    while at < len(extra):
        size = 4 + number(extra, at + 2, 2) if at + 4 <= len(extra) else len(extra) - at
        if at + 4 > len(extra) or number(extra, at, 2) != 1:
            made += extra[at : at + size]
        at += size
    return made


@handle
class ZipInfo:
    def __init__(self, filename: str = "NoName", date_time: Stamp = (1980, 1, 1, 0, 0, 0)) -> None:
        if date_time[0] < 1980:
            raise ValueError("ZIP does not support timestamps before 1980")
        self.__held: Cell[Entry] = cell(Entry(filename, date_time))

    @inner
    def about(self) -> borrow[Entry]:
        return self.__held.at()

    @staticmethod
    def from_file(filename: AnyPath, arcname: AnyPath | None = None, *, strict_timestamps: bool = True) -> "ZipInfo":
        given = fspath(filename)
        found = stat(given)
        is_folder = found.st_mode & 0o170000 == 0o040000
        when = stamp_of(localtime(found.st_mtime))
        if not strict_timestamps and when[0] < 1980:
            when = (1980, 1, 1, 0, 0, 0)
        elif not strict_timestamps and when[0] > 2107:
            when = (2107, 12, 31, 23, 59, 59)
        name = path.normpath(given if arcname is None else fspath(arcname)).lstrip("/")
        if name == "":
            raise IndexError("string index out of range")
        made = ZipInfo(f"{name}/" if is_folder else name, when)
        made.external_attr = (found.st_mode & 0xFFFF) << 16 | (0x10 if is_folder else 0)
        made.file_size = 0 if is_folder else found.st_size
        return made

    def is_dir(self) -> bool:
        return self.filename.endswith("/")

    def FileHeader(self, zip64: bool | None = None) -> bytes:
        return self.about().header(zip64)

    def __repr__(self) -> str:
        made = f"<ZipInfo filename={self.filename!r}"
        if self.compress_type != ZIP_STORED:
            made += f" compress_type={method_name(self.compress_type)}"
        high = self.external_attr >> 16
        low = self.external_attr & 0xFFFF
        if high != 0:
            made += f" filemode={filemode(high)!r}"
        if low != 0:
            made += f" external_attr={low:#x}"
        if not self.is_dir() or self.file_size != 0:
            made += f" file_size={self.file_size}"
        is_packed = self.compress_type != ZIP_STORED or self.file_size != self.compress_size
        if (not self.is_dir() or self.compress_size != 0) and is_packed:
            made += f" compress_size={self.compress_size}"
        return f"{made}>"

    @property
    def orig_filename(self) -> str:
        return self.__held.at().orig_filename

    @orig_filename.setter
    def orig_filename(self, value: str) -> None:
        self.__held.at().orig_filename = value

    @property
    def filename(self) -> str:
        return self.__held.at().filename

    @filename.setter
    def filename(self, value: str) -> None:
        self.__held.at().filename = value

    @property
    def date_time(self) -> Stamp:
        return self.__held.at().date_time

    @date_time.setter
    def date_time(self, value: Stamp) -> None:
        self.__held.at().date_time = value

    @property
    def compress_type(self) -> int:
        return self.__held.at().compress_type

    @compress_type.setter
    def compress_type(self, value: int) -> None:
        self.__held.at().compress_type = value

    @property
    def compress_level(self) -> int | None:
        return self.__held.at().compress_level

    @compress_level.setter
    def compress_level(self, value: int | None) -> None:
        self.__held.at().compress_level = value

    @property
    def comment(self) -> bytes:
        return self.__held.at().comment

    @comment.setter
    def comment(self, value: bytes) -> None:
        self.__held.at().comment = value

    @property
    def extra(self) -> bytes:
        return self.__held.at().extra

    @extra.setter
    def extra(self, value: bytes) -> None:
        self.__held.at().extra = value

    @property
    def create_system(self) -> int:
        return self.__held.at().create_system

    @create_system.setter
    def create_system(self, value: int) -> None:
        self.__held.at().create_system = value

    @property
    def create_version(self) -> int:
        return self.__held.at().create_version

    @create_version.setter
    def create_version(self, value: int) -> None:
        self.__held.at().create_version = value

    @property
    def extract_version(self) -> int:
        return self.__held.at().extract_version

    @extract_version.setter
    def extract_version(self, value: int) -> None:
        self.__held.at().extract_version = value

    @property
    def reserved(self) -> int:
        return self.__held.at().reserved

    @reserved.setter
    def reserved(self, value: int) -> None:
        self.__held.at().reserved = value

    @property
    def flag_bits(self) -> int:
        return self.__held.at().flag_bits

    @flag_bits.setter
    def flag_bits(self, value: int) -> None:
        self.__held.at().flag_bits = value

    @property
    def volume(self) -> int:
        return self.__held.at().volume

    @volume.setter
    def volume(self, value: int) -> None:
        self.__held.at().volume = value

    @property
    def internal_attr(self) -> int:
        return self.__held.at().internal_attr

    @internal_attr.setter
    def internal_attr(self, value: int) -> None:
        self.__held.at().internal_attr = value

    @property
    def external_attr(self) -> int:
        return self.__held.at().external_attr

    @external_attr.setter
    def external_attr(self, value: int) -> None:
        self.__held.at().external_attr = value

    @property
    def header_offset(self) -> int:
        return self.__held.at().header_offset

    @header_offset.setter
    def header_offset(self, value: int) -> None:
        self.__held.at().header_offset = value

    @property
    def CRC(self) -> int:
        return self.__held.at().CRC

    @CRC.setter
    def CRC(self, value: int) -> None:
        self.__held.at().CRC = value

    @property
    def compress_size(self) -> int:
        return self.__held.at().compress_size

    @compress_size.setter
    def compress_size(self, value: int) -> None:
        self.__held.at().compress_size = value

    @property
    def file_size(self) -> int:
        return self.__held.at().file_size

    @file_size.setter
    def file_size(self, value: int) -> None:
        self.__held.at().file_size = value


class Cipher:
    def __init__(self, password: bytes) -> None:
        self.first: int = 305419896
        self.second: int = 591751049
        self.third: int = 878082192
        for byte in password:
            self.turn(byte)

    def turn(self: inout[Self], byte: int) -> None:
        self.first = mixed(byte, self.first)
        self.second = ((self.second + (self.first & 255) & TOP) * 134775813 + 1) & TOP
        self.third = mixed(self.second >> 24, self.third)

    def opened(self: inout[Self], data: bytes) -> bytes:
        made = bytearray()
        for byte in data:
            key = (self.third | 2) & 0xFFFF
            plain = byte ^ ((key * (key ^ 1)) >> 8 & 255)
            self.turn(plain)
            made.append(plain)
        return made.seen()


def crc_row(byte: int) -> int:
    for _ in range(8):
        byte = byte >> 1 ^ 0xEDB88320 if byte & 1 != 0 else byte >> 1
    return byte


CRC_ROWS: list[int] = [crc_row(byte) for byte in range(256)]


def mixed(byte: int, before: int) -> int:
    return before >> 8 ^ CRC_ROWS[(before ^ byte) & 255]


class End:
    def __init__(self, data: bytes, comment: bytes, place: int) -> None:
        self.disk: int = number(data, 4, 2)
        self.disk_start: int = number(data, 6, 2)
        self.total: int = number(data, 10, 2)
        self.size: int = number(data, 12, 4)
        self.offset: int = number(data, 16, 4)
        self.comment: bytes = comment
        self.place: int = place


def wide_end(raw: inout[OpenFile], end: inout[End]) -> None:
    place = end.place - LOCATOR_SIZE
    if place < 0:
        return
    raw.seek(place, 0)
    data = raw.read(LOCATOR_SIZE)
    if len(data) != LOCATOR_SIZE:
        raise OSError("Unknown I/O error")
    if not data.startswith(b"PK\x06\x07"):
        return
    if number(data, 4, 4) != 0 or number(data, 16, 4) > 1:
        raise BadZipFile("zipfiles that span multiple disks are not supported")
    offset = wide_number(data, 8)
    place -= WIDE_END_SIZE
    if offset > place:
        raise BadZipFile("Corrupt zip64 end of central directory locator")
    spare = place - offset
    raw.seek(offset, 0)
    data = raw.read(WIDE_END_SIZE)
    if not data.startswith(b"PK\x06\x06") and offset != place:
        raw.seek(place, 0)
        spare = 0
        data = raw.read(WIDE_END_SIZE)
    if len(data) != WIDE_END_SIZE:
        raise OSError("Unknown I/O error")
    if not data.startswith(b"PK\x06\x06"):
        raise BadZipFile("Zip64 end of central directory record not found")
    end.disk = number(data, 16, 4)
    end.disk_start = number(data, 20, 4)
    end.total = wide_number(data, 32)
    end.size = wide_number(data, 40)
    end.offset = wide_number(data, 48)
    end.place = place - spare
    if end.offset + end.size != offset or wide_number(data, 4) + 12 != WIDE_END_SIZE + spare:
        raise BadZipFile("Corrupt zip64 end of central directory record")


def end_of(raw: inout[OpenFile]) -> End | None:
    size = raw.seek(0, 2)
    start = max(size - END_SIZE, 0)
    raw.seek(start, 0)
    data = raw.read(END_SIZE)
    if len(data) < END_SIZE:
        return None
    found = 0
    if not data.startswith(b"PK\x05\x06") or not data.endswith(b"\0\0"):
        start = max(size - 65535 - END_SIZE, 0)
        raw.seek(start, 0)
        data = raw.read(65535 + END_SIZE)
        found = data.rfind(b"PK\x05\x06")
        if found < 0 or found + END_SIZE > len(data):
            return None
    comment = data[found + END_SIZE : found + END_SIZE + number(data, found + 20, 2)]
    end = End(data[found : found + END_SIZE], comment, start + found)
    wide_end(raw, end)
    return end


class Archive:
    def __init__(self, raw: Cell[OpenFile], mode: str, wide: bool, encoding: str | None) -> None:
        self.raw: Cell[OpenFile] = raw
        self.mode: str = mode
        self.wide: bool = wide
        self.encoding: str | None = encoding
        self.infos: list[ZipInfo] = []
        self.named: dict[str, ZipInfo] = {}
        self.comment: bytes = b""
        self.start: int = 0
        self.sent: int = 0
        self.can_seek: bool = True
        self.is_changed: bool = False
        self.is_writing: bool = False
        self.is_open: bool = True

    def begin(self: inout[Self]) -> None:
        if self.mode == "r":
            self.read_names()
        elif self.mode == "a":
            try:
                self.read_names()
                self.raw.at().seek(self.start, 0)
            except BadZipFile:
                self.start = self.raw.at().seek(0, 2)
                self.is_changed = True
        else:
            self.is_changed = True
            self.can_seek = self.raw.at().can_move()
            self.start = self.raw.at().tell() if self.can_seek else 0

    def read_names(self: inout[Self]) -> None:
        try:
            end = end_of(self.raw.at())
        except OSError:
            raise BadZipFile("File is not a zip file") from None
        if end is None:
            raise BadZipFile("File is not a zip file")
        self.comment = end.comment
        before = end.place - end.size - end.offset
        self.start = end.offset + before
        if self.start < 0:
            raise BadZipFile("Bad offset for central directory")
        self.raw.at().seek(self.start, 0)
        data = self.raw.at().read(end.size)
        at = 0
        while at < end.size:
            if at + ENTRY_SIZE > len(data):
                raise BadZipFile("Truncated central directory")
            at = self.read_row(data, at, before)
        self.find_stops()

    def read_row(self: inout[Self], data: bytes, at: int, before: int) -> int:
        row = data[at : at + ENTRY_SIZE]
        if not row.startswith(b"PK\x01\x02"):
            raise BadZipFile("Bad magic number for central directory")
        flags = number(row, 8, 2)
        name_end = at + ENTRY_SIZE + number(row, 28, 2)
        extra_end = name_end + number(row, 30, 2)
        name = data[at + ENTRY_SIZE : name_end]
        info = ZipInfo(name.decode("utf-8") if flags & UTF8 != 0 else old_text(name, self.encoding))
        entry = info.about()
        entry.extra = data[name_end:extra_end]
        entry.comment = data[extra_end : extra_end + number(row, 32, 2)]
        entry.create_version = row[4]
        entry.create_system = row[5]
        entry.extract_version = row[6]
        entry.reserved = row[7]
        entry.flag_bits = flags
        entry.compress_type = number(row, 10, 2)
        entry.ticks = number(row, 12, 2)
        entry.CRC = number(row, 16, 4)
        entry.compress_size = number(row, 20, 4)
        entry.file_size = number(row, 24, 4)
        entry.volume = number(row, 34, 2)
        entry.internal_attr = number(row, 36, 2)
        entry.external_attr = number(row, 38, 4)
        entry.header_offset = number(row, 42, 4)
        if entry.extract_version > NEWEST:
            raise NotImplementedError(f"zip file version {entry.extract_version / 10:.1f}")
        days = number(row, 14, 2)
        ticks = entry.ticks
        date = ((days >> 9) + 1980, days >> 5 & 15, days & 31)
        entry.date_time = (date[0], date[1], date[2], ticks >> 11, ticks >> 5 & 63, (ticks & 31) * 2)
        entry.read_extra(crc32(name))
        entry.header_offset += before
        self.keep(info)
        return extra_end + number(row, 32, 2)

    def find_stops(self: inout[Self]) -> None:
        places = sorted([(info.header_offset, at) for at, info in enumerate(self.infos)], reverse=True)
        stop = self.start
        for offset, at in places:
            self.infos[at].about().stop = stop
            stop = offset

    def keep(self: inout[Self], info: ZipInfo) -> None:
        self.infos.append(info)
        self.named[info.filename] = info

    def info_of(self, name: str) -> ZipInfo:
        if name not in self.named:
            raise KeyError(f"There is no item named {name!r} in the archive")
        return self.named[name]

    def here(self: inout[Self]) -> int:
        return self.raw.at().tell() if self.can_seek else self.sent

    def put(self: inout[Self], data: bytes) -> None:
        self.raw.at().write(data)
        self.sent += len(data)

    def room_for(self: inout[Self], info: ZipInfo) -> None:
        if self.can_seek:
            self.raw.at().seek(self.start, 0)
        info.header_offset = self.here()
        if info.filename in self.named:
            warn(f"Duplicate name: {info.filename!r}", stacklevel=2)
        if self.mode == "r":
            raise ValueError("write() requires mode 'w', 'x', or 'a'")
        must_be_known(info.compress_type)
        if not self.wide:
            lack = ""
            if len(self.infos) >= MOST_FILES:
                lack = "Files count"
            elif info.file_size > LIMIT:
                lack = "Filesize"
            elif info.header_offset > LIMIT:
                lack = "Zipfile size"
            if lack != "":
                raise LargeZipFile(f"{lack} would require ZIP64 extensions")
        self.is_changed = True

    def write_end(self: inout[Self]) -> None:
        if self.can_seek:
            self.raw.at().seek(self.start, 0)
        for info in self.infos:
            row = info.about().row()
            self.raw.at().write(row)
            self.sent += len(row)
        place = self.here()
        count = len(self.infos)
        size = place - self.start
        offset = self.start
        lack = "Files count" if count > MOST_FILES else ""
        if lack == "" and offset > LIMIT:
            lack = "Central directory offset"
        if lack == "" and size > LIMIT:
            lack = "Central directory size"
        if lack != "":
            if not self.wide:
                raise LargeZipFile(f"{lack} would require ZIP64 extensions")
            kinds = pack("<4sQ2H2L", b"PK\x06\x06", WIDE_END_SIZE - 12, WIDE, WIDE, 0, 0)
            self.put(kinds + pack("<4Q", count, count, size, offset))
            self.put(pack("<4sLQL", b"PK\x06\x07", 0, place, 1))
            count = min(count, 0xFFFF)
            size = min(size, TOP)
            offset = min(offset, TOP)
        self.put(pack("<4s4H2LH", b"PK\x05\x06", 0, 0, count, count, size, offset, len(self.comment)))
        note = self.comment
        self.put(note)
        if self.mode == "a":
            self.raw.at().truncate(None)
        self.raw.at().flush()


class Member(OpenFile):
    def __init__(self, archive: Cell[Archive], info: ZipInfo, place: int, password: bytes) -> None:
        super().__init__(None, "r", -1, False)
        entry = info.about()
        self.is_closed = False
        self.archive: Cell[Archive] = archive
        self.source: Cell[OpenFile] = archive.at().raw
        self.label: str = entry.filename
        self.kind: int = entry.compress_type
        self.start: int = place
        self.packed_size: int = entry.compress_size
        self.size: int = entry.file_size
        self.wanted: int = entry.CRC
        self.password: bytes = password
        self.spot: int = place
        self.packed_left: int = entry.compress_size
        self.left: int = entry.file_size
        self.sum: int = 0
        self.checks: bool = True
        self.tail: bytes = b""
        self.cipher: Cipher | None = None
        self.flow: Flow | None = None
        self.is_over: bool = False
        self.begin()
        self.called(entry.filename, False, True)
        check = entry.ticks >> 8 & 255 if entry.flag_bits & LATER != 0 else entry.CRC >> 24 & 255
        if len(password) > 0 and self.unlocked() != check:
            raise RuntimeError(f"Bad password for file {entry.orig_filename!r}")

    def begin(self: inout[Self]) -> None:
        self.spot = self.start
        self.packed_left = self.packed_size
        self.left = self.size
        self.sum = 0
        self.checks = True
        self.tail = b""
        self.is_over = False
        self.flow = unpacking(-15, "") if self.kind == ZIP_DEFLATED else None

    def unlocked(self: inout[Self]) -> int:
        cipher = Cipher(self.password)
        head = cipher.opened(self.from_archive(12))
        self.packed_left -= 12
        self.cipher = cipher
        return head[11]

    def from_archive(self: inout[Self], count: int) -> bytes:
        if self.archive.at().is_writing:
            how = "while there is an open writing handle on it"
            rest = "Close the writing handle before trying to read."
            raise ValueError(f"Can't read from the ZIP file {how}. {rest}")
        self.source.at().seek(self.spot, 0)
        part = self.source.at().read(count)
        self.spot += len(part)
        return part

    def packed(self: inout[Self], room: int) -> bytes:
        if self.packed_left <= 0:
            return b""
        part = self.from_archive(min(max(room, LEAST) if self.kind == ZIP_DEFLATED else room, self.packed_left))
        self.packed_left -= len(part)
        if len(part) == 0:
            raise EOFError
        cipher = self.cipher
        return part if cipher is None else cipher.opened(part)

    def unpacked(self: inout[Self], room: int) -> bytes:
        data = self.tail
        if min(room, BLOCK) > len(data):
            data += self.packed(min(room, BLOCK) - len(data))
        flow = self.flow
        if flow is None:
            return b""
        made = flow.step(data, Z_SYNC_FLUSH, room)
        status = flow.status
        if status not in (0, 1, -5):
            raise flow.wrong("while decompressing data")
        self.tail = b"" if status == 1 else data[len(data) - flow.left :]
        self.is_over = status == 1 or self.packed_left <= 0 and len(made) < room
        return made

    def taken_out(self: inout[Self], room: int) -> bytes:
        if self.kind == ZIP_DEFLATED:
            made = self.unpacked(room)
        else:
            made = self.packed(room)
            self.is_over = self.packed_left <= 0
        if len(made) > self.left:
            made = made[: self.left]
        self.left -= len(made)
        if self.left <= 0:
            self.is_over = True
        self.sum = crc32(made, self.sum)
        if self.is_over and self.checks and self.sum != self.wanted:
            raise BadZipFile(f"Bad CRC-32 for file {self.label!r}")
        return made

    def pull(self: inout[Self], into: str, at: int, room: int) -> int:
        made = b""
        while len(made) == 0 and not self.is_over:
            made = self.taken_out(room)
        raw_text_fill(into, at, made.held, 0, len(made))
        return len(made)

    def rest(self: inout[Self]) -> int:
        return max(min(self.left, (self.packed_left + len(self.tail)) * 1032), LEAST)

    def move(self: inout[Self], by: int, whence: int) -> int:
        here = self.size - self.left
        wanted = by + (here if whence == 1 else self.size if whence == 2 else 0)
        wanted = max(min(wanted, self.size), 0)
        if wanted != here and self.kind == ZIP_STORED and self.cipher is None:
            self.checks = False
            self.spot += wanted - here
            self.packed_left -= wanted - here
            self.left -= wanted - here
            self.is_over = self.left <= 0
            return wanted
        if wanted < here:
            self.begin()
            if self.cipher is not None:
                self.unlocked()
        while self.size - self.left < wanted:
            if self.is_over:
                break
            self.taken_out(min(wanted - (self.size - self.left), BLOCK))
        return self.size - self.left

    def must_be_open(self, text: str) -> None:
        kind = "read" if text.startswith("read") else "seek on" if text.startswith("seek") else ""
        known = "read from closed file." if kind == "read" else f"{kind} closed file."
        super().must_be_open("I/O operation on closed file." if kind == "" else known)


class Written(OpenFile):
    def __init__(self, archive: Cell[Archive], info: ZipInfo, wide: bool) -> None:
        super().__init__(None, "w", BLOCK, False)
        self.archive: Cell[Archive] = archive
        self.info: ZipInfo = info
        self.wide: bool = wide
        self.sum: int = 0
        self.size: int = 0
        self.packed_size: int = 0
        self.flow: Flow | None = None
        if info.compress_type == ZIP_DEFLATED:
            level = info.compress_level
            self.flow = packing(-1 if level is None else level, -15, 8, 0, "")
        self.is_closed = False
        self.called(info.filename, False, True)

    def can_move(self: inout[Self]) -> bool:
        return False

    def move(self: inout[Self], by: int, whence: int) -> int:
        raise UnsupportedOperation("seek")

    def packed(self: inout[Self], data: bytes, flush: int) -> None:
        flow = self.flow
        made = data if flow is None else flow.step(data, flush, -1)
        self.packed_size += len(made)
        self.archive.at().put(made)

    def push(self: inout[Self], data: str, at: int, count: int) -> int:
        part = bytes(bytes_new(data, at, count))
        self.size += count
        self.sum = crc32(part, self.sum)
        self.packed(part, Z_NO_FLUSH)
        return count

    def end(self: inout[Self]) -> int:
        try:
            self.packed(b"", Z_FINISH)
            self.note()
        finally:
            self.archive.at().is_writing = False
        return 0

    def note(self: inout[Self]) -> None:
        info = self.info
        archive = self.archive.at()
        info.compress_size = self.packed_size
        info.CRC = self.sum
        info.file_size = self.size
        if not self.wide and self.size > LIMIT:
            raise RuntimeError("File size too large, try using force_zip64")
        if not self.wide and self.packed_size > LIMIT:
            raise RuntimeError("Compressed size too large, try using force_zip64")
        if info.flag_bits & LATER != 0:
            sizes = pack("<QQ" if self.wide else "<LL", self.packed_size, self.size)
            archive.put(pack("<LL", 0x08074B50, self.sum) + sizes)
            archive.start = archive.here()
        else:
            archive.start = archive.here()
            archive.raw.at().seek(info.header_offset, 0)
            archive.raw.at().write(info.FileHeader(self.wide))
            archive.raw.at().seek(archive.start, 0)
        archive.keep(info)


class ZipExtFile(BinaryIO):
    def __init__(self, raw: own[OpenFile], mode: str, kind: int) -> None:
        super().__init__(raw, mode)
        self.__kind: int = kind

    @property
    def mode(self) -> str:
        return "rb" if self.stream().at().reads else "wb"

    def __repr__(self) -> str:
        if self.closed:
            return "<zipfile.ZipExtFile [closed]>"
        kind = "" if self.__kind == ZIP_STORED else f" compress_type={method_name(self.__kind)}"
        return f"<zipfile.ZipExtFile name={self.name!r}{kind}>"

    def tell(self) -> int:
        self.stream().at().must_be_open("tell on closed file.")
        return super().tell()


def opened(file: AnyPath, mode: str) -> Cell[OpenFile]:
    hows = {"r": ["rb"], "w": ["w+b", "wb"], "x": ["x+b", "xb"]}.get(mode, ["r+b", "w+b", "wb"])
    for how in hows[:-1]:
        try:
            return cell(OpenFile(file, how, -1, True))
        except OSError:
            pass
    return cell(OpenFile(file, hows[-1], -1, True))


def given_info(name: str | ZipInfo, archive: Archive) -> ZipInfo:
    return name if isinstance(name, ZipInfo) else archive.info_of(name)


class ZipFile:
    filename: str | None
    mode: str
    debug: int
    compression: int
    compresslevel: int | None
    pwd: bytes | None

    def __init__(
        self,
        raw: Cell[OpenFile],
        filename: str | None,
        is_given: bool,
        mode: str,
        compression: int,
        allowZip64: bool,
        compresslevel: int | None,
        strict_timestamps: bool,
        metadata_encoding: str | None,
    ) -> None:
        self.filename = filename
        self.__is_given: bool = is_given
        archive = cell(Archive(raw, mode, allowZip64, metadata_encoding))
        archive.at().begin()
        self.__held: Cell[Archive] = archive
        self.mode = mode
        self.debug = 0
        self.compression = compression
        self.compresslevel = compresslevel
        self.pwd = None
        self.__strict: bool = strict_timestamps

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], *exc: object) -> None:
        self.close()

    def __del__(self: inout[Self]) -> None:
        try:
            self.close()
        except (OSError, ValueError, LargeZipFile):
            pass

    def __repr__(self) -> str:
        archive = self.__held.at()
        if not archive.is_open:
            return "<zipfile.ZipFile [closed]>"
        name = "" if self.filename is None else self.filename
        return f"<zipfile.ZipFile {'file' if self.__is_given else 'filename'}={name!r} mode={self.mode!r}>"

    def close(self: inout[Self]) -> None:
        archive = self.__held.at()
        if not archive.is_open:
            return
        if archive.is_writing:
            how = "while there is an open writing handle on it"
            rest = "Close the writing handle before closing the zip."
            raise ValueError(f"Can't close the ZIP file {how}. {rest}")
        archive.is_open = False
        try:
            if archive.is_changed and archive.mode != "r":
                archive.write_end()
        finally:
            archive.raw = cell(OpenFile(None, "r", -1, False))

    @property
    def comment(self) -> bytes:
        return self.__held.at().comment

    @comment.setter
    def comment(self: inout[Self], comment: bytes) -> None:
        if len(comment) > 65535:
            warn("Archive comment is too long; truncating to 65535 bytes", stacklevel=2)
        self.__held.at().comment = comment[:65535]
        self.__held.at().is_changed = True

    @property
    def NameToInfo(self) -> dict[str, ZipInfo]:
        return self.__held.at().named.copy()

    @property
    def filelist(self) -> list[ZipInfo]:
        return self.infolist()

    def namelist(self) -> list[str]:
        return [info.filename for info in self.__held.at().infos]

    def infolist(self) -> list[ZipInfo]:
        return self.__held.at().infos.copy()

    def getinfo(self, name: str) -> ZipInfo:
        return self.__held.at().info_of(name)

    def setpassword(self: inout[Self], pwd: bytes | None) -> None:
        self.pwd = None if pwd == b"" else pwd

    def printdir(self) -> None:
        print(f"{'File Name':<46} {'Modified    ':>19} {'Size':>12}")
        for info in self.infolist():
            when = info.date_time
            date = f"{when[0]}-{when[1]:02}-{when[2]:02} {when[3]:02}:{when[4]:02}:{when[5]:02}"
            print(f"{info.filename:<46} {date} {info.file_size:>12}")

    def testzip(self) -> str | None:
        for info in self.infolist():
            try:
                with self.open(info.filename) as member:
                    while len(member.read(1048576)) > 0:
                        pass
            except BadZipFile:
                return info.filename
        return None

    def read(self, name: str | ZipInfo, pwd: bytes | None = None) -> bytes:
        with self.open(name, "r", pwd) as member:
            return member.read()

    def open(
        self, name: str | ZipInfo, mode: str = "r", pwd: bytes | None = None, *, force_zip64: bool = False
    ) -> ZipExtFile:
        if mode not in ("r", "w"):
            raise ValueError('open() requires mode "r" or "w"')
        has_password = pwd is not None and pwd != b""
        if has_password and mode == "w":
            raise ValueError("pwd is only supported for reading files")
        if not self.__held.at().is_open:
            raise ValueError("Attempt to use ZIP archive that was already closed")
        if mode == "r":
            return self.__member(given_info(name, self.__held.at()), pwd if has_password else self.pwd)
        if isinstance(name, ZipInfo):
            return self.__writer(name, force_zip64)
        info = ZipInfo(name)
        info.compress_type = self.compression
        info.compress_level = self.compresslevel
        return self.__writer(info, force_zip64)

    @inner
    def __member(self, info: ZipInfo, pwd: bytes | None) -> ZipExtFile:
        archive = self.__held.at()
        if archive.is_writing:
            how = "while there is an open writing handle on it"
            rest = "Close the writing handle before trying to read."
            raise ValueError(f"Can't read from the ZIP file {how}. {rest}")
        entry = info.about()
        raw = archive.raw.at()
        raw.seek(entry.header_offset, 0)
        head = raw.read(FILE_SIZE)
        if len(head) != FILE_SIZE:
            raise BadZipFile("Truncated file header")
        if not head.startswith(b"PK\x03\x04"):
            raise BadZipFile("Bad magic number for file header")
        name = raw.read(number(head, 26, 2))
        if entry.flag_bits & 32 != 0:
            raise NotImplementedError("compressed patched data (flag bit 5)")
        if entry.flag_bits & 64 != 0:
            raise NotImplementedError("strong encryption (flag bit 6)")
        shown = name.decode("utf-8") if number(head, 6, 2) & UTF8 != 0 else old_text(name, archive.encoding)
        if shown != entry.orig_filename:
            raise BadZipFile(f"File name in directory {entry.orig_filename!r} and header {name!r} differ.")
        place = entry.header_offset + FILE_SIZE + number(head, 26, 2) + number(head, 28, 2)
        if 0 <= entry.stop < place + entry.compress_size:
            overlap = f"Overlapped entries: {entry.orig_filename!r} (possible zip bomb)"
            if entry.stop != entry.header_offset:
                raise BadZipFile(overlap)
            warn(overlap, stacklevel=2)
        password = b"" if pwd is None or entry.flag_bits & 1 == 0 else pwd
        if entry.flag_bits & 1 != 0 and password == b"":
            raise RuntimeError(f"File {entry.filename!r} is encrypted, password required for extraction")
        must_be_known(entry.compress_type)
        return ZipExtFile(Member(self.__held, info, place, password), "rb", entry.compress_type)

    @inner
    def __writer(self, info: ZipInfo, force_zip64: bool) -> ZipExtFile:
        archive = self.__held.at()
        if force_zip64 and not archive.wide:
            raise ValueError("force_zip64 is True, but allowZip64 was False when opening the ZIP file.")
        if archive.is_writing:
            how = "while there is another write handle open on it"
            raise ValueError(f"Can't write to the ZIP file {how}. Close the first handle before opening another.")
        info.compress_size = 0
        info.CRC = 0
        info.flag_bits = UTF8 if archive.can_seek else UTF8 | LATER
        if info.external_attr == 0:
            info.external_attr = 0o600 << 16
        is_wide = force_zip64 or info.file_size * 1.05 > LIMIT
        if is_wide and not archive.wide:
            raise LargeZipFile("Filesize would require ZIP64 extensions")
        archive.room_for(info)
        archive.put(info.FileHeader(is_wide))
        target = Written(self.__held, info, is_wide)
        archive.is_writing = True
        return ZipExtFile(target, "wb", info.compress_type)

    @inner
    def __must_take(self, end: str) -> None:
        if not self.__held.at().is_open:
            raise ValueError("Attempt to write to ZIP archive that was already closed")
        if self.__held.at().is_writing:
            raise ValueError(f"Can't write to ZIP archive while an open writing handle exists{end}")

    def write(
        self,
        filename: AnyPath,
        arcname: AnyPath | None = None,
        compress_type: int | None = None,
        compresslevel: int | None = None,
    ) -> None:
        self.__must_take("")
        info = ZipInfo.from_file(filename, arcname, strict_timestamps=self.__strict)
        if info.is_dir():
            self.mkdir(info)
            return
        info.compress_type = self.compression if compress_type is None else compress_type
        info.compress_level = self.compresslevel if compresslevel is None else compresslevel
        source = OpenFile(filename, "rb", -1, True)
        with self.open(info, "w") as target:
            while True:
                part = source.chunk(BLOCK)
                if len(part) == 0:
                    break
                target.write(part)

    def writestr(
        self,
        zinfo_or_arcname: str | ZipInfo,
        data: str | bytes | bytearray,
        compress_type: int | None = None,
        compresslevel: int | None = None,
    ) -> None:
        part = data.encode("utf-8") if isinstance(data, str) else bytes_seen(data)
        self.__must_take(".")
        info = self.__fresh(zinfo_or_arcname)
        if compress_type is not None:
            info.compress_type = compress_type
        if compresslevel is not None:
            info.compress_level = compresslevel
        info.file_size = len(part)
        with self.open(info, "w") as target:
            target.write(part)

    @inner
    def __fresh(self, given: str | ZipInfo) -> ZipInfo:
        if isinstance(given, ZipInfo):
            return given
        fixed = environ.get("SOURCE_DATE_EPOCH", "")
        made = ZipInfo(given, stamp_of(localtime(time()) if fixed == "" else gmtime(int(fixed))))
        made.compress_type = self.compression
        made.compress_level = self.compresslevel
        made.external_attr = 0o40775 << 16 | 0x10 if made.is_dir() else 0o600 << 16
        return made

    def mkdir(self, zinfo_or_directory_name: str | ZipInfo, mode: int = 511) -> None:
        if isinstance(zinfo_or_directory_name, ZipInfo):
            info = zinfo_or_directory_name
            if not info.is_dir():
                raise ValueError("The given ZipInfo does not describe a directory")
        else:
            name = zinfo_or_directory_name
            info = ZipInfo(name if name.endswith("/") else f"{name}/")
            info.external_attr = ((0o40000 | mode) & 0xFFFF) << 16 | 0x10
        archive = self.__held.at()
        if not archive.is_open:
            raise ValueError("Attempt to write ZIP archive that was already closed")
        archive.room_for(info)
        archive.keep(info)
        archive.put(info.FileHeader(False))
        archive.start = archive.here()

    def extract(self, member: str | ZipInfo, path: AnyPath | None = None, pwd: bytes | None = None) -> str:
        return self.__taken_to(given_info(member, self.__held.at()), getcwd() if path is None else fspath(path), pwd)

    def extractall(
        self, path: AnyPath | None = None, members: list[str] | None = None, pwd: bytes | None = None
    ) -> None:
        folder = getcwd() if path is None else fspath(path)
        names = self.namelist() if members is None else list(members)
        for name in names:
            self.__taken_to(self.getinfo(name), folder, pwd)

    @inner
    def __taken_to(self, info: ZipInfo, folder: str, pwd: bytes | None) -> str:
        name = "/".join([part for part in info.filename.split("/") if part not in ("", ".", "..")])
        if name == "" and not info.is_dir():
            raise ValueError("Empty filename.")
        target = path.normpath(path.join(folder, name))
        above = path.dirname(target)
        if above != "" and not path.exists(above):
            makedirs(above, exist_ok=True)
        if info.is_dir():
            if not path.isdir(target):
                mkdir(target)
            return target
        with self.open(info, "r", pwd) as source:
            out = OpenFile(target, "wb", -1, True)
            while True:
                part = source.read1(BLOCK)
                if len(part) == 0:
                    break
                out.write(part)
            out.close()
        return target


def ZipFile__made[F: (AnyPath, BinaryIO)](
    file: F,
    mode: str = "r",
    compression: int = ZIP_STORED,
    allowZip64: bool = True,
    compresslevel: int | None = None,
    *,
    strict_timestamps: bool = True,
    metadata_encoding: str | None = None,
) -> ZipFile:
    if mode not in ("r", "w", "x", "a"):
        raise ValueError("ZipFile requires mode 'r', 'w', 'x', or 'a'")
    must_be_known(compression)
    if metadata_encoding is not None and metadata_encoding != "" and mode != "r":
        raise ValueError("metadata_encoding is only supported for reading files")
    is_given = isinstance(file, BinaryIO)
    if isinstance(file, BinaryIO):
        raw = file.stream()
        name = raw.at().name
    else:
        raw = opened(file, mode)
        name = fspath(file)
    return ZipFile(
        raw, name, is_given, mode, compression, allowZip64, compresslevel, strict_timestamps, metadata_encoding
    )


def is_zip(raw: Cell[OpenFile]) -> bool:
    try:
        end = end_of(raw.at())
        if end is None:
            return False
        if end.total == 0 and end.size == 0 and end.offset == 0:
            return True
        if end.disk != end.disk_start or end.size < ENTRY_SIZE:
            return False
        raw.at().seek(end.place - end.size, 0)
        row = raw.at().read(ENTRY_SIZE)
        return len(row) == ENTRY_SIZE and row.startswith(b"PK\x01\x02")
    except (OSError, BadZipFile):
        return False


def is_zipfile[F: (AnyPath, BinaryIO)](filename: F) -> bool:
    if isinstance(filename, BinaryIO):
        raw = filename.stream()
        place = raw.at().tell()
        found = is_zip(raw)
        raw.at().seek(place, 0)
        return found
    else:
        try:
            return is_zip(cell(OpenFile(filename, "rb", -1, True)))
        except OSError:
            return False
